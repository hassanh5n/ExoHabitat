"""Phase 1 regression tests. No network, API server or database required."""
import json
from math import nextafter, inf
from pathlib import Path
import sys

import pytest
from pydantic import ValidationError

# The standalone pytest launcher puts tests/ on sys.path, not the project root.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.app.config import CURATED_WORLDS
from backend.app.data import CATALOG, get_world
from backend.app.physics.crop_engine import compute_base_telemetry, evaluate_crop, viability_score
from backend.app.physics.habitat_engine import (
    compute_solar, effective_dose_msv_day, evaluate_structure, habitat_budget, thermal_load_kw,
)
from backend.app.physics.thermodynamics import boiling_point_k, liquid_water_viable, water_phase
from backend.app.schemas.eval import EvalReport
from backend.app.schemas.mission import ActionRequest, ActionResponse, ScoutPlan, VisualState
from backend.app.schemas.world import WorldConfig

MARS = get_world("mars")
MOON = get_world("moon")
TITAN = get_world("titan")
EUROPA = get_world("europa")
CLOUD = get_world("venus", "CLOUD_DECK")
DOME = "pressurized_dome"
RTG = "nuclear_rtg"
SOLAR = "solar_array"
DRILL = "ice_drill"
SHIELD = "regolith_scrubber"
BAY = "hydroponic_bay"
PLATFORM = "aerostat_platform"
BATTERY = "battery_bank"
BASE = [RTG, DOME, DRILL, SHIELD]


def site(world=MARS, **changes):
    data = world.model_dump()
    data["physics"].update(changes)
    return WorldConfig.model_validate(data)


def test_presets_and_mars_contract():
    worlds = json.loads(CURATED_WORLDS.read_text(encoding="utf-8"))
    assert len(worlds) == 8
    expected = {
        ("mars", "SURFACE"): (3.721, 0.0063, 210, 586.2),
        ("moon", "SURFACE"): (1.62, 0, 220, 1361),
        ("titan", "SURFACE"): (1.352, 1.45, 94, 15),
        ("venus", "SURFACE"): (8.87, 92, 737, 2601),
        ("venus", "CLOUD_DECK"): (8.72, 1, 325, 2601),
        ("europa", "SURFACE"): (1.315, 1e-12, 102, 50.5),
    }
    for raw in worlds:
        w = WorldConfig.model_validate(raw)
        assert w.model_dump(mode="json") == raw
        if w.world_id not in {"jupiter", "sun"}:
            p = w.physics
            assert (p.gravity_ms2, p.surface_pressure_atm, p.temp_mean_k, p.solar_flux_wm2) == (
                expected.pop((w.world_id, w.active_altitude_mode)))
    assert not expected
    assert MARS.physics.atmosphere_composition == {"CO2": 95.3, "N2": 2.6, "Ar": 1.9, "O2": .17}
    assert MARS.physics.estimated_fields == []
    assert MARS.visuals.heightmap_id == "mars_jezero"
    assert MARS.visuals.terrain_seed == 4201
    with pytest.raises(KeyError):
        get_world("mars", "CLOUD_DECK")


def test_strict_nested_contracts():
    for invalid in ({"gravity_ms2": "3.7"}, {"temp_mean_k": inf}, {"temp_min_k": 230},
                    {"surface_pressure_atm": -1}, {"surface_traversable": 1},
                    {"atmosphere_composition": {"CO2": 90, "N2": 11}}, {"pressure": 1}):
        with pytest.raises(ValidationError):
            site(**invalid)
    for changes in ({"active_altitude_mode": "ORBIT"}, {"engine": "script"},
                    {"visuals": dict(MARS.visuals.model_dump(), fog_color_hex="invalid")}):
        with pytest.raises(ValidationError):
            WorldConfig.model_validate({**MARS.model_dump(), **changes})
    with pytest.raises(ValidationError):
        ActionRequest(session_id="a", action_type="BUILD", position=[1, 2, 3])
    with pytest.raises(ValidationError):
        ActionRequest(session_id="a", action_type="BUILD", item_id="invalid")
    with pytest.raises(ValidationError):
        ScoutPlan(best_site=[0, 1], site_score=1, slope_deg=12, solar_exposure=1,
                  path_waypoints=[[1]], total_distance_m=1, estimated_battery_pct=50)
    assert EvalReport.model_json_schema()["additionalProperties"] is False


def test_response_round_trip_and_visual_states():
    assert {s.value for s in VisualState} == {
        "OPERATIONAL", "UNPOWERED", "FROZEN", "CRUSHED_OR_MELTED", "TOXIC_WILT", "RADIATION_DAMAGED"}
    state = dict(session_id="test", world_id="mars", altitude_mode="SURFACE", structures=BASE,
                 crops=[], rover_pos=[0, 0], resources=compute_base_telemetry(MARS, BASE))
    for outcome in (evaluate_structure(MARS, SOLAR), evaluate_crop(MARS, "dwarf_potato")):
        response = ActionResponse(state=state, outcome=outcome)
        assert ActionResponse.model_validate_json(response.model_dump_json()) == response


def test_catalog_complete():
    assert set(CATALOG.structures) == {DOME, RTG, SOLAR, DRILL, SHIELD, BAY, PLATFORM, BATTERY}
    assert set(CATALOG.crops) == {
        "dwarf_potato", "spirulina_algae", "dwarf_wheat", "extremophile_lichen"}
    assert CATALOG.structures[DOME].pressure_atm == 1
    assert CATALOG.structures[DOME].temp_k == 294
    assert CATALOG.structures[PLATFORM].ptfe_coating


def test_clausius_clapeyron_and_triple_point():
    for pressure_atm in (0, 1e-12, nextafter(.00604, 0)):
        assert boiling_point_k(pressure_atm) is None
        assert water_phase(pressure_atm, 294) == "SUBLIMATION_ZONE"
    assert boiling_point_k(.00604) == pytest.approx(268.46467143)
    assert boiling_point_k(.0063) == pytest.approx(269.0873765)
    assert not liquid_water_viable(.0063, 273.16)
    assert boiling_point_k(1) == pytest.approx(373.15)
    assert boiling_point_k(2) > 373.15
    assert water_phase(1, 273.159) == "FROZEN"
    assert liquid_water_viable(1, 273.16)
    assert liquid_water_viable(1, 373.15)
    assert water_phase(1, 373.151) == "BOILING"


def test_nonphysical_inputs_rejected():
    for invalid in (-1, float("nan"), inf):
        with pytest.raises(ValueError):
            boiling_point_k(invalid)
        with pytest.raises(ValueError):
            water_phase(1, invalid)
        with pytest.raises(ValueError):
            thermal_load_kw(invalid, 294)
        with pytest.raises(ValueError):
            effective_dose_msv_day(invalid, dome=True, shield=True)
    for transmission in (0, .0099, 1.01, float("nan")):
        with pytest.raises(ValueError):
            compute_solar(100, transmission)


def test_solar_outputs_and_duty():
    assert compute_solar(586.2, .7) == pytest.approx(2.297904)
    assert compute_solar(1361, 1) == pytest.approx(7.6216)
    assert compute_solar(2601, .03) == pytest.approx(.436968)
    assert compute_solar(2601, .65) == pytest.approx(9.46764)
    assert compute_solar(15, .02) == pytest.approx(.00168)
    assert compute_solar(1000, 1, area_m2=20, efficiency=.1, duty_factor=.25) == .5
    assert compute_solar(1000, 1, day_length_hours=100) == pytest.approx(5.6)
    assert compute_solar(1000, 1, day_length_hours=101) == 0
    assert compute_solar(1000, 1, day_length_hours=101, has_battery=True) == pytest.approx(5.6)


def test_thermal_boundaries():
    assert thermal_load_kw(0, 220) == pytest.approx(2.7916115793)
    assert thermal_load_kw(.0063, 210) == pytest.approx(3.0081148593)
    assert thermal_load_kw(.009999, 210) == thermal_load_kw(0, 210)
    assert thermal_load_kw(.01, 210) > thermal_load_kw(0, 210)
    assert thermal_load_kw(1.45, 94) == pytest.approx(9.6991012042)
    assert thermal_load_kw(1, 294) == thermal_load_kw(1, 305) == 0
    assert thermal_load_kw(1, 305.001) > 0
    assert thermal_load_kw(1, 325) == pytest.approx(1.674)


@pytest.mark.parametrize("pressure_atm,temp_k,allowed", [(15, 420, True), (15.001, 294, False),
                                                       (1, 420.001, False)])
def test_structure_limits(pressure_atm, temp_k, allowed):
    w = site(surface_pressure_atm=pressure_atm, temp_mean_k=temp_k, temp_max_k=450)
    result = evaluate_structure(w, DOME, [RTG])
    assert result.allowed is allowed
    if not allowed:
        assert result.visual_state == "CRUSHED_OR_MELTED"
        assert result.power_delta_kw == 0


def test_radiation_attenuation_and_exact_limit():
    assert effective_dose_msv_day(1, dome=False, shield=True) == 1
    assert effective_dose_msv_day(1, dome=True, shield=False) == pytest.approx(.65)
    assert effective_dose_msv_day(1, dome=True, shield=True) == pytest.approx(.15)
    safe = site(radiation_msv_day=.5 / .65)
    assert evaluate_crop(safe, "spirulina_algae", [RTG, DOME, DRILL]).viable
    assert not evaluate_crop(site(radiation_msv_day=.77), "spirulina_algae", [RTG, DOME, DRILL]).viable


def test_module_draws_and_prerequisites():
    assert evaluate_structure(MARS, RTG).power_delta_kw == 12
    assert evaluate_structure(MARS, SOLAR).power_delta_kw == pytest.approx(2.297904)
    assert evaluate_structure(MARS, DOME, [SOLAR, SOLAR]).power_delta_kw == pytest.approx(-3.0081148593)
    assert evaluate_structure(MARS, DRILL, [RTG]).power_delta_kw == -2.5
    assert evaluate_structure(MARS, SHIELD, [RTG]).power_delta_kw == -1.5
    assert evaluate_structure(MARS, BAY, [RTG, DOME]).power_delta_kw == -3
    assert evaluate_structure(MARS, BATTERY, [RTG]).power_delta_kw == pytest.approx(-.2)
    assert evaluate_structure(MARS, BAY, [RTG]).failure_code == "DOME_REQUIRED"
    assert evaluate_structure(MARS, PLATFORM, [RTG]).failure_code == "CLOUD_DECK_REQUIRED"
    for module in (DOME, DRILL, SHIELD, BATTERY):
        assert evaluate_structure(MARS, module).visual_state == "UNPOWERED"
    assert habitat_budget(MARS, [DRILL]).water_l_sol == 0
    assert habitat_budget(MARS, [RTG, DRILL]).water_l_sol == 100
    assert habitat_budget(site(water_source="NONE"), [RTG, DRILL]).failure.failure_code == "NO_ICE"


def test_mars_open_air_and_dormancy():
    result = evaluate_crop(MARS, "dwarf_potato", BASE, "OPEN_AIR")
    assert not result.viable and result.yield_kcal_sol == 0
    assert {"LOW_PRESSURE", "TOO_COLD", "FROZEN"} <= set(result.failure_reasons)
    assert "SUBLIMATION_ZONE" not in result.failure_reasons
    assert result.visual_state == "FROZEN"
    assert "TOXIC_REGOLITH" in evaluate_crop(MARS, "dwarf_potato").failure_reasons
    lichen = evaluate_crop(MARS, "extremophile_lichen")
    assert lichen.dormant and not lichen.viable and lichen.yield_kcal_sol == 0


@pytest.mark.parametrize("crop_id,min_temp_k,yield_kcal_sol", [
    ("dwarf_potato", 283, 2400), ("spirulina_algae", 288, 1800),
    ("dwarf_wheat", 285, 2100), ("extremophile_lichen", 253, 0)])
def test_crops(crop_id, min_temp_k, yield_kcal_sol):
    assert CATALOG.crops[crop_id].min_temp_k == min_temp_k
    active = evaluate_crop(MARS, crop_id, BASE)
    assert active.viable and active.visual_state == "OPERATIONAL"
    assert active.yield_kcal_sol == yield_kcal_sol
    assert active.produces_o2 == (crop_id == "spirulina_algae")
    dry = evaluate_crop(MARS, crop_id, [RTG, DOME, SHIELD])
    assert dry.failure_code == "NO_WATER" and dry.yield_kcal_sol == 0
    assert not dry.produces_o2
    assert "TOO_COLD" in evaluate_crop(MARS, crop_id).failure_reasons
    assert evaluate_crop(MARS, crop_id, [DOME, DRILL]).visual_state == "UNPOWERED"


@pytest.mark.parametrize("crop_id", ["dwarf_potato", "dwarf_wheat"])
def test_perchlorate_treatment(crop_id):
    raw = evaluate_crop(MARS, crop_id, [RTG, DOME, DRILL])
    assert raw.failure_code == "TOXIC_REGOLITH" and raw.visual_state == "TOXIC_WILT"
    assert evaluate_crop(MARS, crop_id, [RTG, DOME, DRILL, BAY], "HYDROPONIC").viable
    assert not evaluate_crop(MARS, crop_id, BASE, "DOME_RAW_SOIL").viable
    assert evaluate_crop(MARS, crop_id, BASE, "DOME_SCRUBBED").viable
    assert evaluate_crop(MARS, crop_id, BASE, "HYDROPONIC").failure_code == "HYDROPONICS_REQUIRED"
    assert evaluate_crop(MARS, crop_id, [RTG, DOME, DRILL], "DOME_SCRUBBED").failure_code == "SCRUBBER_REQUIRED"


def test_open_air_exception_and_obligate_dome():
    warm = site(surface_pressure_atm=.21, temp_mean_k=283, surface_hazards=[],
                radiation_msv_day=.5, water_source="LIQUID_WATER")
    assert evaluate_crop(warm, "dwarf_potato").viable
    assert evaluate_crop(site(warm, surface_pressure_atm=.2), "dwarf_potato").failure_code == "LOW_PRESSURE"
    assert evaluate_crop(site(warm, temp_mean_k=282), "dwarf_potato").failure_code == "TOO_COLD"
    assert evaluate_crop(warm, "extremophile_lichen").viable
    for crop_id in ("spirulina_algae", "dwarf_wheat"):
        assert evaluate_crop(warm, crop_id, [RTG]).failure_code == "DOME_REQUIRED"
    assert evaluate_crop(warm, "dwarf_wheat", [RTG, DOME]).failure_code == "UNTREATED_SOIL"
    assert evaluate_crop(warm, "spirulina_algae", [DOME]).failure_code == "INSUFFICIENT_POWER"


def test_wheat_reserves_power_across_crops():
    assert compute_base_telemetry(MARS, BASE).net_power_kw == 8
    full = compute_base_telemetry(MARS, BASE, ["dwarf_wheat"] * 4)
    assert full.net_power_kw == 0 and full.viability_score == 100
    overloaded = compute_base_telemetry(MARS, BASE, ["dwarf_wheat"] * 5)
    assert overloaded.net_power_kw == -2 and not overloaded.growing_crops
    assert not overloaded.habitat_stable and overloaded.water_l_sol == 0
    assert "INSUFFICIENT_POWER" in overloaded.bottlenecks


def test_titan_solar_and_rtg_heat_recovery():
    assert evaluate_structure(TITAN, SOLAR).failure_code == "INSUFFICIENT_POWER"
    assert evaluate_structure(TITAN, DOME, [SOLAR, BATTERY]).visual_state == "UNPOWERED"
    budget = habitat_budget(TITAN, [RTG, DOME, DRILL])
    assert budget.thermal_kw == pytest.approx(5.6991012042)
    assert budget.net_power_kw == pytest.approx(3.8008987958)
    assert budget.dome_stable and budget.water_l_sol == 100
    assert evaluate_crop(TITAN, "spirulina_algae", [RTG, DOME, DRILL]).viable


def test_moon_354_hour_night_storage_and_radiation():
    unbuffered = evaluate_structure(MOON, SOLAR)
    assert unbuffered.failure_code == "LONG_NIGHT"
    assert "354 h" in unbuffered.physics_evidence[0]
    assert not habitat_budget(MOON, [SOLAR, DOME]).dome_stable
    buffered = [SOLAR, BATTERY, DOME, DRILL]
    assert habitat_budget(MOON, buffered).net_power_kw == pytest.approx(2.1299884207)
    assert evaluate_crop(MOON, "dwarf_potato", buffered).visual_state == "RADIATION_DAMAGED"
    assert evaluate_crop(MOON, "dwarf_potato", [*buffered, SHIELD]).viable
    assert evaluate_crop(MOON, "dwarf_potato", [SOLAR, *BASE]).viable


def test_venus_surface_vs_cloud_deck():
    surface = get_world("venus")
    for item in CATALOG.structures:
        result = evaluate_structure(surface, item)
        assert not result.allowed and result.visual_state == "CRUSHED_OR_MELTED"
        assert result.recommended_mode == "CLOUD_DECK" and "50 km" in result.required_fixes[0]
    assert evaluate_crop(surface, "dwarf_potato", BASE).failure_code == "CRUSHED_OR_MELTED"
    assert evaluate_structure(CLOUD, DOME, [RTG]).failure_code == "AEROSTAT_REQUIRED"
    assert evaluate_structure(CLOUD, PLATFORM, [SOLAR]).allowed
    base = [PLATFORM, SOLAR, DOME]
    budget = habitat_budget(CLOUD, base)
    assert budget.dome_stable and budget.net_power_kw == pytest.approx(6.29364)
    assert habitat_budget(CLOUD, [PLATFORM, RTG, DOME]).thermal_kw == pytest.approx(1.674)
    assert evaluate_structure(CLOUD, DRILL, base).failure_code == "NO_ICE"
    assert evaluate_crop(CLOUD, "spirulina_algae", base).failure_code == "NO_WATER"


def test_europa_requires_verified_ice_shelter():
    assert EUROPA.physics.radiation_msv_day == 5400
    for item in CATALOG.structures:
        assert not evaluate_structure(EUROPA, item).allowed
    surface = [RTG, DOME, SHIELD]
    exposed = evaluate_crop(EUROPA, "dwarf_potato", surface)
    assert exposed.visual_state == "RADIATION_DAMAGED" and exposed.failure_code == "RADIATION_LETHAL"
    assert "ICE_SHELTER" in exposed.required_fixes[0]
    assert habitat_budget(EUROPA, surface).radiation_msv_day == pytest.approx(810)
    assert not evaluate_crop(EUROPA, "dwarf_potato", BASE, ice_shelter_dose_msv_day=.51).viable
    assert evaluate_crop(EUROPA, "dwarf_potato", BASE, ice_shelter_dose_msv_day=.5).viable
    assert not evaluate_structure(EUROPA, SOLAR, BASE, ice_shelter_dose_msv_day=.5).allowed
    with pytest.raises(ValueError):
        habitat_budget(EUROPA, [RTG, DOME], ice_shelter_dose_msv_day=.1)


def test_surface_ice_burial_from_dome_and_drill():
    assert habitat_budget(EUROPA, [RTG, DRILL]).radiation_msv_day == 5400
    assert evaluate_structure(EUROPA, DRILL, [RTG, DOME]).allowed
    for structures in ([RTG, DRILL, DOME], BASE):
        telemetry = compute_base_telemetry(EUROPA, structures, ["spirulina_algae"])
        assert telemetry.radiation_msv_day == pytest.approx(5400 / 2**15)
        assert telemetry.viability_score == 100
    assert evaluate_crop(EUROPA, "dwarf_potato", BASE).viable
    assert habitat_budget(MARS, BASE).radiation_msv_day == pytest.approx(.67 * .15)


@pytest.mark.parametrize("world_id,gravity_ms2", [("jupiter", 24.79), ("sun", 274)])
def test_orbital_only(world_id, gravity_ms2):
    world = get_world(world_id)
    assert not world.physics.surface_traversable
    assert world.physics.gravity_ms2 == gravity_ms2
    assert world.physics.surface_pressure_atm > 1000
    assert world.physics.temp_mean_k > 165
    if world_id == "sun":
        assert world.physics.temp_mean_k == 5778
    for item in CATALOG.structures:
        result = evaluate_structure(world, item)
        assert not result.allowed and result.failure_code == "NOT_TRAVERSABLE"
        assert result.power_delta_kw == 0 and result.recommended_mode == "ORBIT"
    for crop_id in CATALOG.crops:
        assert evaluate_crop(world, crop_id, BASE).failure_code == "NOT_TRAVERSABLE"
    assert compute_base_telemetry(world, BASE, ["spirulina_algae"]).viability_score == 0


def test_score_weights():
    inputs = dict(net_power_kw=-1, habitat_stable=False, water_l_sol=0, radiation_msv_day=.51,
                  growing=False)
    assert viability_score(**inputs) == 0
    for key, value, points in [("net_power_kw", 0, 25), ("habitat_stable", True, 25),
                               ("water_l_sol", 100, 20), ("radiation_msv_day", .5, 15),
                               ("growing", True, 15)]:
        assert viability_score(**{**inputs, key: value}) == points


def test_telemetry_repeatable_and_order_independent():
    crops = ["spirulina_algae", "dwarf_potato"]
    result = compute_base_telemetry(MARS, BASE, crops)
    assert compute_base_telemetry(MARS, BASE[::-1], crops) == result
    assert result.viability_score == 100 and result.o2_balance == "PRODUCTION"
    assert result.growing_crops == crops and not result.bottlenecks
    assert compute_base_telemetry(MARS, BASE).viability_score == 85
    failed = compute_base_telemetry(MARS, [RTG, DOME, DRILL], ["dwarf_potato"])
    assert failed.viability_score == 85 and not failed.growing_crops
    assert "TOXIC_REGOLITH" in failed.bottlenecks


def test_power_failure_preserves_exposure_diagnostics_in_json():
    wheat = evaluate_crop(MARS, "dwarf_wheat")
    payload = json.loads(wheat.model_dump_json())
    assert payload["failure_code"] == "INSUFFICIENT_POWER"
    assert payload["visual_state"] == "UNPOWERED"
    assert {"DOME_REQUIRED", "TOO_COLD", "NO_WATER", "TOXIC_REGOLITH"} <= set(payload["failure_reasons"])
    assert not wheat.viable and wheat.yield_kcal_sol == 0
