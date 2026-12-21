"""Version 1 wire contracts. The version is metadata, not a WorldConfig field."""
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Text = Annotated[str, Field(min_length=1, pattern=r"\S")]
Color = Annotated[str, Field(pattern=r"^#[0-9A-Fa-f]{6}$")]
NonNegative = Annotated[float, Field(ge=0)]
Positive = Annotated[float, Field(gt=0)]
Fraction = Annotated[float, Field(ge=0, le=1)]
Percent = Annotated[float, Field(ge=0, le=100)]
AltitudeMode = Literal["SURFACE", "CLOUD_DECK", "ORBIT"]
BodyClass = Literal["TERRESTRIAL_PLANET", "MOON", "GAS_GIANT", "STAR",
                    "ROCKY_EXOPLANET", "SUB_NEPTUNE"]


class Contract(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False,
                              frozen=True, json_schema_extra={"x-version": 1})


class WorldPhysics(Contract):
    gravity_ms2: Positive
    surface_pressure_atm: NonNegative
    temp_mean_k: Positive
    temp_min_k: Positive
    temp_max_k: Positive
    solar_flux_wm2: NonNegative
    day_length_hours: Positive
    radiation_msv_day: NonNegative
    atmosphere_composition: dict[Text, Percent]
    surface_hazards: list[Text]
    water_source: Literal["SUBSURFACE_ICE", "SURFACE_ICE", "LIQUID_WATER", "NONE", "UNKNOWN"]
    surface_traversable: bool
    estimated_fields: list[Text]

    @model_validator(mode="after")
    def check_ranges(self) -> Self:
        if not self.temp_min_k <= self.temp_mean_k <= self.temp_max_k:
            raise ValueError("Mean temperature must lie within the temperature range")
        if sum(self.atmosphere_composition.values()) > 100.000001:
            raise ValueError("Atmospheric percentages exceed 100")
        return self


class WorldVisuals(Contract):
    heightmap_id: Text
    terrain_seed: int
    max_elevation_m: NonNegative
    ground_albedo_hex: Color
    ground_roughness: Fraction
    sky_zenith_hex: Color
    sky_horizon_hex: Color
    fog_color_hex: Color
    fog_density: NonNegative
    sun_color_hex: Color
    sun_intensity: NonNegative
    sun_angular_scale: Positive
    particle_effect: Text
    skybox_body: Text


class WorldSummary(Contract):
    world_id: Text
    display_name: Text
    body_class: BodyClass
    data_provenance: Literal["CURATED_NASA_FACT_SHEET", "NASA_EXOPLANET_TAP"]
    altitude_modes: list[AltitudeMode] = Field(min_length=1)


class WorldConfig(WorldSummary):
    active_altitude_mode: AltitudeMode
    physics: WorldPhysics
    visuals: WorldVisuals

    @model_validator(mode="after")
    def check_mode(self) -> Self:
        if self.active_altitude_mode not in self.altitude_modes:
            raise ValueError("Unsupported altitude mode")
        if self.body_class in ("STAR", "GAS_GIANT", "SUB_NEPTUNE") and self.physics.surface_traversable:
            raise ValueError("No traversable surface")
        return self


class CompileRequest(Contract):
    world_id: Text
    altitude_mode: AltitudeMode | None = None


class ExoplanetSearchHit(Contract):
    world_id: Text
    pl_name: Text
    hostname: Text
    sy_dist: NonNegative | None = None  # parsecs, NASA column name


class HealthResponse(Contract):
    status: Text
    llm_configured: bool
    cached_worlds: int = Field(ge=0)
