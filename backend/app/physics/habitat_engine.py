"""Steady-state power, thermal and radiation budgets for a proposed base."""
from dataclasses import dataclass
from math import isfinite, log1p
from typing import Sequence

from ..data import CATALOG
from ..schemas.mission import ActionOutcome, CropId, StructureId, StructureOutcome, VisualState
from ..schemas.world import WorldConfig
from .constants import (
    CONDUCTION_PRESSURE_ATM, COOLING_THRESHOLD_K, DOME, DOME_ATTENUATION,
    EMISSIVITY, INSULATION_W_M2_K, LONG_NIGHT_DAY_HOURS, MAX_PRESSURE_ATM,
    MAX_TEMP_K, SAFE_DOSE_MSV_DAY, SOLAR_ARRAY, SOLAR_PENALTY_DAY_HOURS,
    STEFAN_BOLTZMANN_W_M2_K4, TRANSMISSION,
)

MODULES = CATALOG.structures


def compute_solar(solar_flux_wm2: float, transmission: float, *,
                  area_m2: float = SOLAR_ARRAY.area_m2, efficiency: float = SOLAR_ARRAY.efficiency,
                  duty_factor: float = 0.5, day_length_hours: float = 24,
                  has_battery: bool = False) -> float:
    """Firm kW. An unbuffered array cannot carry a >100 h cycle through darkness."""
    if not all(isfinite(v) and v >= 0 for v in (solar_flux_wm2, area_m2, day_length_hours)):
        raise ValueError("Invalid flux, area or day length")
    if not (0.01 <= transmission <= 1 and 0 <= efficiency <= 1 and 0 <= duty_factor <= 1):
        raise ValueError("Invalid solar transmission, efficiency or duty factor")
    if day_length_hours > SOLAR_PENALTY_DAY_HOURS and not has_battery:
        return 0.0
    return solar_flux_wm2 * area_m2 * efficiency * transmission * duty_factor / 1000


def thermal_load_kw(pressure_atm: float, temp_k: float, *,
                    interior_temp_k: float = DOME.temp_k, area_m2: float = DOME.area_m2) -> float:
    if not all(isfinite(v) and v >= 0 for v in (pressure_atm, temp_k, interior_temp_k, area_m2)):
        raise ValueError("Invalid pressure, temperature or area")
    conductance_w_k = INSULATION_W_M2_K * area_m2
    conduction_w = 0.0
    if pressure_atm >= CONDUCTION_PRESSURE_ATM:
        conduction_w = (conductance_w_k * max(0, interior_temp_k - temp_k)
                        * (1 + 0.35 * log1p(pressure_atm)))
    radiation_w = (EMISSIVITY * STEFAN_BOLTZMANN_W_M2_K4 * area_m2
                   * max(0, interior_temp_k**4 - temp_k**4))
    cooling_w = 0.0
    if temp_k > COOLING_THRESHOLD_K:
        cooling_w = 2.5 * conductance_w_k * max(0, temp_k - interior_temp_k)
    return (conduction_w + radiation_w + cooling_w) / 1000


def effective_dose_msv_day(radiation_msv_day: float, *, dome: bool, shield: bool) -> float:
    if not isfinite(radiation_msv_day) or radiation_msv_day < 0:
        raise ValueError("Invalid daily radiation dose")
    if not dome:
        return radiation_msv_day
    attenuation = MODULES["regolith_scrubber"].radiation_attenuation if shield else DOME_ATTENUATION
    return radiation_msv_day * (1 - attenuation)


@dataclass(frozen=True)
class Budget:
    generation_kw: float
    demand_kw: float
    thermal_kw: float
    water_l_sol: float
    radiation_msv_day: float
    dome_stable: bool
    failure: ActionOutcome | None

    @property
    def net_power_kw(self) -> float:
        return self.generation_kw - self.demand_kw


def _failure(state: VisualState, code: str, fix: str, evidence: str, mode=None) -> ActionOutcome:
    return ActionOutcome(visual_state=state, failure_reasons=[code], required_fixes=[fix],
                         physics_evidence=[evidence], recommended_mode=mode)


def deployment_failure(world: WorldConfig, structures: Sequence[StructureId]) -> ActionOutcome | None:
    p = world.physics
    cloud = world.active_altitude_mode == "CLOUD_DECK"
    if world.active_altitude_mode == "ORBIT" or (not p.surface_traversable and not cloud):
        return _failure(VisualState.CRUSHED_OR_MELTED, "NOT_TRAVERSABLE",
                        "Switch to orbital probe mode.", f"{world.body_class} has no landing site.", "ORBIT")
    if p.surface_pressure_atm > MAX_PRESSURE_ATM or p.temp_mean_k > MAX_TEMP_K:
        venus = world.world_id == "venus"
        return _failure(VisualState.CRUSHED_OR_MELTED, "CRUSHED_OR_MELTED",
                        "Use a PTFE-coated aerostat at 50 km." if venus else "Use an orbital probe.",
                        f"{p.surface_pressure_atm:g} atm, {p.temp_mean_k:g} K",
                        "CLOUD_DECK" if venus else "ORBIT")
    modules = [MODULES[item] for item in structures]
    if cloud and not any(m.ptfe_coating for m in modules):
        return _failure(VisualState.CRUSHED_OR_MELTED, "AEROSTAT_REQUIRED",
                        "Deploy the PTFE-coated aerostat_platform.", "Acid mist and no solid ground.")
    if not cloud and "aerostat_platform" in structures:
        return _failure(VisualState.UNPOWERED, "CLOUD_DECK_REQUIRED",
                        "Use a surface foundation.", "Buoyant platform requires a cloud deck.")
    if any(m.requires_dome for m in modules) and "pressurized_dome" not in structures:
        return _failure(VisualState.UNPOWERED, "DOME_REQUIRED",
                        "Install a pressurized_dome.", "Hydroponics requires an enclosed habitat.")
    if "ice_drill" in structures and p.water_source not in MODULES["ice_drill"].sources:
        return _failure(VisualState.UNPOWERED, "NO_ICE",
                        "Select a site with accessible water ice.", p.water_source)
    return None


def habitat_budget(world: WorldConfig, structures: Sequence[StructureId], *,
                   light_kw: float = 0, ice_shelter_dose_msv_day: float | None = None) -> Budget:
    """Evaluate the entire proposed configuration, independent of build order.

    A supplied site dose takes precedence over the surface-ice burial model.
    """
    if not isfinite(light_kw) or light_kw < 0:
        raise ValueError("Invalid lighting demand")
    p = world.physics
    failure = deployment_failure(world, structures)
    if failure:
        return Budget(0, 0, 0, 0, p.radiation_msv_day, False, failure)

    modules = [MODULES[item] for item in structures]
    domes = structures.count("pressurized_dome")
    dose_msv_day = effective_dose_msv_day(p.radiation_msv_day, dome=bool(domes),
                                         shield="regolith_scrubber" in structures)
    if ice_shelter_dose_msv_day is not None:
        if not domes or "ice_drill" not in structures:
            raise ValueError("Ice shelter requires a dome and ice drill")
        if not 0 <= ice_shelter_dose_msv_day <= p.radiation_msv_day:
            raise ValueError("Invalid ice shelter dose")
        dose_msv_day = ice_shelter_dose_msv_day
    elif p.water_source == "SURFACE_ICE" and domes and "ice_drill" in structures:
        overburden_m, half_value_layer_m = 3.0, 0.2
        dose_msv_day = p.radiation_msv_day * 0.5 ** (overburden_m / half_value_layer_m)
    if "LETHAL_JOVIAN_RADIATION" in p.surface_hazards and dose_msv_day > SAFE_DOSE_MSV_DAY:
        failure = _failure(VisualState.RADIATION_DAMAGED, "RADIATION_LETHAL",
                           "Build an ICE_SHELTER with pressurized_dome, ice_drill and nuclear_rtg.",
                           f"{p.radiation_msv_day:g} mSv/day outside, {dose_msv_day:g} mSv/day effective.")
        return Budget(0, 0, 0, 0, dose_msv_day, False, failure)

    arrays = structures.count("solar_array")
    battery = any(m.bridges_long_nights for m in modules)
    solar_kw = compute_solar(p.solar_flux_wm2,
                             TRANSMISSION.get((world.world_id, world.active_altitude_mode), 1.0),
                             day_length_hours=p.day_length_hours, has_battery=battery) * arrays
    if "LOW_INSOLATION" in p.surface_hazards:
        solar_kw = 0.0  # docs/03 excludes these arrays as dependable base power
    generation_kw = solar_kw + sum(max(0, m.power_delta_kw) for m in modules)
    thermal_kw = domes * thermal_load_kw(p.surface_pressure_atm, p.temp_mean_k)
    if p.temp_mean_k < DOME.temp_k:
        thermal_kw = max(0, thermal_kw - sum(m.waste_heat_kw for m in modules))
    demand_kw = thermal_kw + light_kw + sum(max(0, -m.power_delta_kw) for m in modules)
    if arrays and not generation_kw and "LOW_INSOLATION" not in p.surface_hazards and (
            p.day_length_hours > LONG_NIGHT_DAY_HOURS and not battery):
        failure = _failure(VisualState.UNPOWERED, "LONG_NIGHT",
                           "Add a battery_bank or nuclear_rtg.",
                           f"{p.day_length_hours / 2:g} h night without storage.")
    elif generation_kw < demand_kw or (arrays and not generation_kw):
        failure = _failure(VisualState.UNPOWERED, "INSUFFICIENT_POWER",
                           "Add dependable generation such as nuclear_rtg.",
                           f"{generation_kw:g} kW available, {demand_kw:g} kW required.")
    water_l_sol = 0 if failure else sum(m.water_l_sol for m in modules)
    return Budget(generation_kw, demand_kw, thermal_kw, water_l_sol, dose_msv_day,
                  bool(domes and not failure), failure)


def evaluate_structure(world: WorldConfig, item_id: StructureId,
                       current_structures: Sequence[StructureId] = (), *,
                       current_crops: Sequence[CropId] = (),
                       ice_shelter_dose_msv_day: float | None = None) -> StructureOutcome:
    """Delta includes changes to thermal recovery and buffered solar output."""
    proposed = [*current_structures, item_id]
    light_kw = sum(CATALOG.crops[c].light_kw for c in current_crops)
    after = habitat_budget(world, proposed, light_kw=light_kw,
                           ice_shelter_dose_msv_day=ice_shelter_dose_msv_day)
    before = habitat_budget(world, current_structures, light_kw=light_kw,
                            ice_shelter_dose_msv_day=ice_shelter_dose_msv_day
                            if "ice_drill" in current_structures and "pressurized_dome" in current_structures
                            else None)
    failure = after.failure
    if item_id == "solar_array" and not failure and "LOW_INSOLATION" in world.physics.surface_hazards:
        failure = _failure(VisualState.UNPOWERED, "INSUFFICIENT_POWER", "Use nuclear_rtg.",
                           f"{world.physics.solar_flux_wm2:g} W/m² incident flux.")
    outcome = failure or ActionOutcome(
        visual_state=VisualState.OPERATIONAL, failure_reasons=[], required_fixes=[],
        physics_evidence=[f"{after.net_power_kw:g} kW net, {after.radiation_msv_day:g} mSv/day."])
    delta_kw = after.net_power_kw - before.net_power_kw
    if failure and failure.failure_code not in ("LONG_NIGHT", "INSUFFICIENT_POWER"):
        delta_kw = 0
    return StructureOutcome(**outcome.model_dump(), allowed=failure is None,
                            power_delta_kw=delta_kw, thermal_load_kw=after.thermal_kw)
