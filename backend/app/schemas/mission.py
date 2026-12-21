"""Mission requests, tool outcomes and telemetry. Positions are [x, z] in metres."""
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, JsonValue, model_validator

from .world import AltitudeMode, Contract, Fraction, NonNegative, Percent, Text, WorldPhysics

Position = Annotated[list[float], Field(min_length=2, max_length=2)]
StructureId = Literal["solar_array", "nuclear_rtg", "battery_bank", "pressurized_dome",
                      "aerostat_platform", "ice_drill", "regolith_scrubber", "hydroponic_bay"]
CropId = Literal["dwarf_potato", "spirulina_algae", "dwarf_wheat", "extremophile_lichen"]
GrowingMethod = Literal["OPEN_AIR", "DOME_RAW_SOIL", "DOME_SCRUBBED", "HYDROPONIC"]


class VisualState(StrEnum):
    OPERATIONAL = "OPERATIONAL"
    UNPOWERED = "UNPOWERED"
    FROZEN = "FROZEN"
    CRUSHED_OR_MELTED = "CRUSHED_OR_MELTED"
    TOXIC_WILT = "TOXIC_WILT"
    RADIATION_DAMAGED = "RADIATION_DAMAGED"


class SessionRequest(Contract):
    world_id: Text
    altitude_mode: AltitudeMode


class ActionRequest(Contract):
    session_id: Text
    action_type: Text
    item_id: StructureId | CropId | None = None
    position: Position | None = None
    prompt: Text | None = None


class ActionOutcome(Contract):
    visual_state: VisualState
    failure_reasons: list[Text]
    required_fixes: list[Text]
    physics_evidence: list[Text]
    recommended_mode: AltitudeMode | None = None

    failure_code: Text | None = Field(
        default_factory=lambda data: next(iter(data["failure_reasons"]), None)
    )

    @model_validator(mode="after")
    def primary_reason(self):
        primary = next(iter(self.failure_reasons), None)
        if self.failure_code != primary:
            raise ValueError("Primary failure must match the first diagnosis")
        return self


class StructureOutcome(ActionOutcome):
    allowed: bool
    power_delta_kw: float
    thermal_load_kw: NonNegative


class CropOutcome(ActionOutcome):
    viable: bool
    yield_kcal_sol: NonNegative
    dormant: bool = False
    produces_o2: bool = False


class BaseTelemetry(Contract):
    net_power_kw: float
    thermal_load_kw: NonNegative
    water_l_sol: NonNegative
    o2_balance: Literal["PRODUCTION", "NONE"]
    radiation_msv_day: NonNegative
    viability_score: int = Field(ge=0, le=100)
    bottlenecks: list[Text]
    habitat_stable: bool
    growing_crops: list[CropId]


class MissionState(SessionRequest):
    session_id: Text
    structures: list[StructureId]
    crops: list[CropId]
    rover_pos: Position
    resources: BaseTelemetry


class ScoutRequest(Contract):
    world_id: Text
    rover_pos: Position
    objective: Literal["SOLAR", "SHELTER", "BALANCED"]


class ScoutPlan(Contract):
    best_site: Position
    site_score: Fraction
    slope_deg: float = Field(ge=0, le=90)
    solar_exposure: Fraction
    path_waypoints: list[Position]
    total_distance_m: NonNegative
    estimated_battery_pct: Percent


class WorldPhysicsSummary(WorldPhysics):
    boiling_point_k: NonNegative | None


class ToolTrace(Contract):
    name: Text
    arguments: dict[str, JsonValue]
    result: StructureOutcome | CropOutcome | ScoutPlan | BaseTelemetry | WorldPhysicsSummary


class AgentRequest(Contract):
    session_id: Text
    prompt: Text


class AgentResponse(Contract):
    state: MissionState
    llm_mode: Literal["LLM_TOOL_CALL", "DETERMINISTIC_FALLBACK"] = "DETERMINISTIC_FALLBACK"
    narration: Text | None = None
    tool_calls: list[ToolTrace] = Field(default_factory=list)
    guardrail_applied: bool = False
    scout_plan: ScoutPlan | None = None


class ActionResponse(AgentResponse):
    outcome: StructureOutcome | CropOutcome
