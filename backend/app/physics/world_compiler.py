"""Deterministic pscomppars -> v1 WorldConfig. No network or database I/O."""
from hashlib import sha256
from math import isfinite

from ..data import get_world
from ..schemas.world import WorldConfig, WorldPhysics, WorldVisuals
from .constants import MAX_TEMP_K, STEFAN_BOLTZMANN_W_M2_K4

SOLAR_RADIUS_M = 695_700_000
AU_M = 149_597_870_700
WIEN_NM_K = 2_897_772


def world_id_for(name: str) -> str:
    return "exo_" + "_".join(name.lower().split())


def starlight_hex(temp_k: float) -> str:
    """Bin Wien peak wavelengths using the four art-direction bands in docs/03."""
    peak_nm = WIEN_NM_K / temp_k
    if peak_nm > WIEN_NM_K / 3800:
        return "#FF9E6D"
    if peak_nm > WIEN_NM_K / 5200:
        return "#FFD1A3"
    if peak_nm >= WIEN_NM_K / 6000:
        return "#FFF5E8"
    return "#D6E8FF"


def _positive(row: dict, key: str) -> float | None:
    value = row.get(key)
    if value is None:
        return None
    if type(value) not in (int, float) or not isfinite(value) or value <= 0:
        raise ValueError(f"Invalid {key}")
    return float(value)


def _mass_earth(radius_earth: float) -> float:
    # docs/03 rocky fit, then invert the Neptunian R ~ 0.808 M^0.589
    # branch. The Jovian radius plateau cannot be uniquely inverted.
    if radius_earth < 1.5:
        return radius_earth ** 3.58
    return min(317.8, (radius_earth / 0.808) ** (1 / .589))


class WorldCompiler:
    @staticmethod
    def compile(row: dict) -> WorldConfig:
        name = row.get("pl_name")
        radius_earth = _positive(row, "pl_rade")
        if not isinstance(name, str) or not name.strip() or radius_earth is None:
            raise ValueError("A planet name and radius are required")
        world_id = world_id_for(name)
        rocky = radius_earth <= 1.75
        body = "ROCKY_EXOPLANET" if rocky else "SUB_NEPTUNE" if radius_earth <= 3.5 else "GAS_GIANT"
        mode = "SURFACE" if rocky else "ORBIT"
        # Direct catalog conversions use the measured inputs. Mark all model
        # choices, including equilibrium as a proxy for surface temperature.
        estimates = ["body_class", "altitude_modes", "active_altitude_mode",
                     "surface_traversable", "surface_pressure_atm", "temp_mean_k",
                     "temp_min_k", "temp_max_k", "day_length_hours", "radiation_msv_day",
                     "atmosphere_composition", "surface_hazards", "water_source",
                     *WorldVisuals.model_fields]
        mass_earth = _positive(row, "pl_bmasse")
        if mass_earth is None or row.get("pl_bmassprov") not in (None, "Mass"):
            estimates.extend(["pl_bmasse", "gravity_ms2"])
        if mass_earth is None:
            mass_earth = _mass_earth(radius_earth)
        gravity_ms2 = 9.80665 * mass_earth / radius_earth**2

        temp_k = _positive(row, "pl_eqt")
        star_k = _positive(row, "st_teff")
        insol_earth = _positive(row, "pl_insol")
        sigma = STEFAN_BOLTZMANN_W_M2_K4
        if insol_earth is not None:
            flux_wm2 = 1361 * insol_earth
        else:
            estimates.append("solar_flux_wm2")
            radius_solar = _positive(row, "st_rad")
            orbit_au = _positive(row, "pl_orbsmax")
            if star_k and radius_solar and orbit_au:
                flux_wm2 = sigma * star_k**4 * (radius_solar * SOLAR_RADIUS_M / (orbit_au * AU_M))**2
            elif temp_k:
                flux_wm2 = 4 * sigma * temp_k**4
            else:
                raise ValueError("Insufficient data for stellar flux")
        if temp_k is None:
            # Uniform reradiation and zero Bond albedo.
            temp_k = (flux_wm2 / (4 * sigma)) ** .25
            estimates.append("pl_eqt")
        if star_k is None:
            star_k = 5778
            estimates.append("st_teff")

        # No measured diurnal range. Use a synchronous rotation proxy for
        # close orbits, and a nominal day elsewhere. Never infer accessible ice.
        period_days = _positive(row, "pl_orbper")
        day_hours = period_days * 24 if period_days and period_days <= 20 else 24
        thin = 180 <= temp_k <= 350 and radius_earth >= .5
        pressure_atm = (.1 if thin else .001) if rocky else 0
        hazards = ["UNKNOWN_RADIATION", "THIN_ATMOSPHERE" if thin else "LOW_PRESSURE_EBULLISM"]
        if not rocky:
            hazards = ["NO_SOLID_SURFACE"]
        elif temp_k > MAX_TEMP_K:
            hazards.append("EXTREME_HEAT")
        physics = WorldPhysics(
            gravity_ms2=gravity_ms2, surface_pressure_atm=pressure_atm,
            temp_mean_k=temp_k, temp_min_k=temp_k, temp_max_k=temp_k,
            solar_flux_wm2=flux_wm2, day_length_hours=day_hours,
            radiation_msv_day=1, atmosphere_composition={"CO2": 95, "N2": 5} if rocky else {},
            surface_hazards=hazards, water_source="UNKNOWN", surface_traversable=rocky,
            estimated_fields=estimates,
        )
        # Reuse a shared mesh until dedicated exoplanet assets exist.
        seed = int.from_bytes(sha256(world_id.encode()).digest()[:4], "big")
        template = get_world(("mars" if thin else "moon") if rocky else "jupiter")
        visuals = WorldVisuals(**{
            **template.visuals.model_dump(), "terrain_seed": seed,
            "sun_color_hex": starlight_hex(star_k), "sun_intensity": flux_wm2 / 1361,
            "fog_density": .01 * pressure_atm, "skybox_body": "NONE", "particle_effect": "NONE",
        })
        return WorldConfig(world_id=world_id, display_name=name, body_class=body,
                           data_provenance="NASA_EXOPLANET_TAP", altitude_modes=[mode],
                           active_altitude_mode=mode, physics=physics, visuals=visuals)
