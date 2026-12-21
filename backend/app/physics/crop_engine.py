"""Evaluate crop attempts and score an entire base using a shared power budget."""
from typing import Sequence, get_args

from ..data import CATALOG
from ..schemas.mission import BaseTelemetry, CropId, CropOutcome, GrowingMethod, StructureId, VisualState
from ..schemas.world import WorldConfig
from .constants import DOME, SAFE_DOSE_MSV_DAY
from .habitat_engine import Budget, MODULES, habitat_budget
from .thermodynamics import WaterPhase, water_phase


def _assess(world: WorldConfig, structures: Sequence[StructureId], crop_id: CropId,
            method: GrowingMethod | None, budget: Budget) -> CropOutcome:
    crop = CATALOG.crops[crop_id]
    p = world.physics
    failure = budget.failure
    if failure and failure.failure_code not in ("INSUFFICIENT_POWER", "LONG_NIGHT"):
        return CropOutcome(**failure.model_dump(), viable=False, yield_kcal_sol=0)

    if method is not None and method not in get_args(GrowingMethod):
        raise ValueError("Unknown growing method")
    has_dome = "pressurized_dome" in structures
    scrubber = any(MODULES[s].removes_perchlorates for s in structures)
    hydroponics = any(MODULES[s].bypasses_soil for s in structures)
    if method is None:
        if not has_dome:
            method = "OPEN_AIR"
        elif hydroponics:
            method = "HYDROPONIC"
        elif scrubber:
            method = "DOME_SCRUBBED"
        else:
            method = "DOME_RAW_SOIL"

    indoors = method != "OPEN_AIR" and budget.dome_stable
    temp_k = DOME.temp_k if indoors else p.temp_mean_k
    pressure_atm = DOME.pressure_atm if indoors else p.surface_pressure_atm
    dose_msv_day = budget.radiation_msv_day if indoors else p.radiation_msv_day
    phase = water_phase(pressure_atm, temp_k)
    # A power outage exposes the crop to ambient conditions. Report those
    # hazards too, while retaining the original electrical failure first.
    reasons = list(failure.failure_reasons) if failure else []
    fixes = list(failure.required_fixes) if failure else []
    evidence = list(failure.physics_evidence) if failure else []
    state = failure.visual_state if failure else VisualState.OPERATIONAL

    def reject(code: str, fix: str, visual: VisualState) -> None:
        nonlocal state
        if not reasons:
            state = visual
        if code not in reasons:
            reasons.append(code)
        if fix not in fixes:
            fixes.append(fix)

    if (method != "OPEN_AIR" and not has_dome) or (method == "OPEN_AIR" and crop.dome == "REQUIRED"):
        reject("DOME_REQUIRED", "Install a powered pressurized_dome.", VisualState.UNPOWERED)
    if not indoors and crop.dome == "CONDITIONAL" and pressure_atm <= crop.min_open_pressure_atm:
        reject("LOW_PRESSURE", "Grow inside a pressurized_dome.", VisualState.FROZEN)
    if temp_k < crop.min_temp_k:
        reject("TOO_COLD", "Heat the habitat.", VisualState.FROZEN)
    if phase != WaterPhase.LIQUID:
        reject(phase.value, "Maintain liquid water in a temperature-controlled dome.",
               VisualState.CRUSHED_OR_MELTED if phase == WaterPhase.BOILING else VisualState.FROZEN)
    if budget.water_l_sol == 0 and p.water_source != "LIQUID_WATER":
        reject("NO_WATER", "Supply liquid water from a powered ice_drill.", VisualState.UNPOWERED)
    if method == "HYDROPONIC" and not hydroponics:
        reject("HYDROPONICS_REQUIRED", "Install a hydroponic_bay.", VisualState.UNPOWERED)
    if method == "DOME_SCRUBBED" and not scrubber:
        reject("SCRUBBER_REQUIRED", "Install a regolith_scrubber.", VisualState.UNPOWERED)
    treated = ((method == "HYDROPONIC" and hydroponics)
               or (method in ("DOME_SCRUBBED", "OPEN_AIR") and scrubber))
    if not treated and crop.soil != "NONE":
        if "TOXIC_PERCHLORATES" in p.surface_hazards:
            reject("TOXIC_REGOLITH", "Use regolith_scrubber or hydroponic_bay.", VisualState.TOXIC_WILT)
        elif crop.soil == "TREATED":
            reject("UNTREATED_SOIL", "Use regolith_scrubber or hydroponic_bay.", VisualState.TOXIC_WILT)
    if crop.requires_power and budget.generation_kw <= 0:
        reject("INSUFFICIENT_POWER", "Power the photobioreactor.", VisualState.UNPOWERED)
    if dose_msv_day > SAFE_DOSE_MSV_DAY:
        reject("RADIATION_LETHAL", "Shield the habitat or use a subsurface shelter.",
               VisualState.RADIATION_DAMAGED)

    dormant = crop.can_dormant and "TOO_COLD" in reasons and phase == WaterPhase.FROZEN
    return CropOutcome(viable=not reasons, visual_state=state, failure_reasons=reasons,
                       required_fixes=fixes, dormant=dormant,
                       yield_kcal_sol=0 if reasons else crop.yield_kcal_sol,
                       produces_o2=crop.produces_o2 and not reasons,
                       physics_evidence=[*evidence, f"{pressure_atm:g} atm, {temp_k:g} K, {phase.value}",
                                         f"{dose_msv_day:g} mSv/day, {budget.water_l_sol:g} L/sol",
                                         f"{budget.net_power_kw:g} kW net"])


def evaluate_crop(world: WorldConfig, crop_id: CropId, current_structures: Sequence[StructureId] = (),
                  growing_method: GrowingMethod | None = None, *,
                  current_crops: Sequence[CropId] = (),
                  ice_shelter_dose_msv_day: float | None = None) -> CropOutcome:
    light_kw = sum(CATALOG.crops[c].light_kw for c in [*current_crops, crop_id])
    budget = habitat_budget(world, current_structures, light_kw=light_kw,
                            ice_shelter_dose_msv_day=ice_shelter_dose_msv_day)
    return _assess(world, current_structures, crop_id, growing_method, budget)


def viability_score(*, net_power_kw: float, habitat_stable: bool, water_l_sol: float,
                    radiation_msv_day: float, growing: bool) -> int:
    return (25 * (net_power_kw >= 0) + 25 * habitat_stable + 20 * (water_l_sol > 0)
            + 15 * (radiation_msv_day <= SAFE_DOSE_MSV_DAY) + 15 * growing)


def compute_base_telemetry(world: WorldConfig, structures: Sequence[StructureId] = (),
                           crops: Sequence[CropId] = (), *,
                           ice_shelter_dose_msv_day: float | None = None) -> BaseTelemetry:
    """Score the proposed loadout. Reserve lighting for all crops simultaneously."""
    budget = habitat_budget(world, structures, light_kw=sum(CATALOG.crops[c].light_kw for c in crops),
                            ice_shelter_dose_msv_day=ice_shelter_dose_msv_day)
    results = [_assess(world, structures, c, None, budget) for c in crops]
    growing = [c for c, result in zip(crops, results) if result.viable]
    bottlenecks = list(budget.failure.failure_reasons) if budget.failure else []
    if not budget.dome_stable:
        bottlenecks.append("NO_STABLE_HABITAT")
    if not budget.water_l_sol and world.physics.water_source != "LIQUID_WATER":
        bottlenecks.append("NO_WATER")
    if budget.radiation_msv_day > SAFE_DOSE_MSV_DAY:
        bottlenecks.append("RADIATION_LETHAL")
    for result in results:
        bottlenecks.extend(result.failure_reasons)
    score = viability_score(net_power_kw=budget.net_power_kw, habitat_stable=budget.dome_stable,
                            water_l_sol=budget.water_l_sol, radiation_msv_day=budget.radiation_msv_day,
                            growing=bool(growing))
    if budget.failure and budget.failure.failure_code != "INSUFFICIENT_POWER":
        score = 0
    return BaseTelemetry(net_power_kw=budget.net_power_kw, thermal_load_kw=budget.thermal_kw,
                         water_l_sol=budget.water_l_sol, radiation_msv_day=budget.radiation_msv_day,
                         viability_score=score, habitat_stable=budget.dome_stable, growing_crops=growing,
                         o2_balance="PRODUCTION" if any(r.produces_o2 for r in results) else "NONE",
                         bottlenecks=list(dict.fromkeys(bottlenecks)))
