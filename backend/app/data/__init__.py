"""Validate packaged JSON once. Return independent copies of mutable world data."""
from typing import Literal, get_args

from pydantic import TypeAdapter, model_validator

from ..config import CATALOG_ITEMS, CURATED_WORLDS
from ..schemas.mission import CropId, StructureId
from ..schemas.world import AltitudeMode, Contract, Fraction, NonNegative, Positive, WorldConfig, WorldSummary


class Structure(Contract):
    category: Literal["Power", "Storage", "Habitat", "Water", "Soil", "Ag-Tech"]
    power_model: Literal["FIXED", "SOLAR", "THERMAL"] = "FIXED"
    power_delta_kw: float = 0
    area_m2: Positive | None = None
    efficiency: Fraction | None = None
    waste_heat_kw: NonNegative = 0
    pressure_atm: Positive | None = None
    temp_k: Positive | None = None
    water_l_sol: NonNegative = 0
    sources: list[str] = []
    radiation_attenuation: Fraction = 0
    bridges_long_nights: bool = False
    ptfe_coating: bool = False
    requires_dome: bool = False
    removes_perchlorates: bool = False
    bypasses_soil: bool = False

    @model_validator(mode="after")
    def check_parameters(self):
        if self.power_model == "SOLAR" and not (self.area_m2 and self.efficiency):
            raise ValueError("Solar array requires area and efficiency")
        if self.power_model == "THERMAL" and not (self.area_m2 and self.temp_k and self.pressure_atm):
            raise ValueError("Dome requires area, temperature and pressure")
        return self


class Crop(Contract):
    min_temp_k: Positive
    dome: Literal["REQUIRED", "CONDITIONAL", "OPTIONAL"]
    min_open_pressure_atm: NonNegative = 0
    soil: Literal["NONE", "NONTOXIC", "TREATED"]
    requires_power: bool = False
    light_kw: NonNegative = 0
    produces_o2: bool = False
    can_dormant: bool = False
    yield_kcal_sol: NonNegative


class Catalog(Contract):
    structures: dict[StructureId, Structure]
    crops: dict[CropId, Crop]

    @model_validator(mode="after")
    def check_inventory(self):
        if set(self.structures) != set(get_args(StructureId)) or set(self.crops) != set(get_args(CropId)):
            raise ValueError("Incomplete module or crop catalog")
        return self


CATALOG = Catalog.model_validate_json(CATALOG_ITEMS.read_bytes())
_presets = TypeAdapter(list[WorldConfig]).validate_json(CURATED_WORLDS.read_bytes(), strict=True)
_worlds = {(w.world_id, w.active_altitude_mode): w for w in _presets}
if len(_worlds) != len(_presets):
    raise ValueError("Duplicate world and altitude mode")


def get_world(world_id: str, altitude_mode: AltitudeMode = "SURFACE") -> WorldConfig:
    return _worlds[world_id, altitude_mode].model_copy(deep=True)


def curated_worlds() -> list[WorldSummary]:
    return [WorldSummary(**w.model_dump(include=set(WorldSummary.model_fields)))
            for w in _presets if w.active_altitude_mode == "SURFACE"]
