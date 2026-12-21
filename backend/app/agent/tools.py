"""Only the server supplies the world, current inventory and rover origin."""
import asyncio
from typing import Literal

from pydantic import model_validator

from ..data import curated_worlds, get_world
from ..data.nasa_tap_client import NasaTapClient
from ..physics import crop_engine, habitat_engine
from ..physics.thermodynamics import boiling_point_k
from ..schemas.mission import (
    CropId, CropOutcome, GrowingMethod, MissionState, Position, ScoutPlan, ScoutRequest, StructureId,
    StructureOutcome, ToolTrace, WorldPhysicsSummary,
)
from ..schemas.world import AltitudeMode, Contract, Text, WorldConfig
from ..spatial.site_scout import scout
from ..spatial.terrain_grid import grid_coords

VENUS_MODES = {"venus_surface": "SURFACE", "venus_cloud_deck": "CLOUD_DECK"}
CURATED_IDS = {w.world_id for w in curated_worlds()}


async def resolve_world(tap: NasaTapClient, world_id: str,
                        mode: AltitudeMode | None = None) -> WorldConfig:
    if world_id in VENUS_MODES:
        if mode and mode != VENUS_MODES[world_id]:
            raise ValueError("Conflicting Venus altitude mode")
        mode, world_id = VENUS_MODES[world_id], "venus"
    if world_id in CURATED_IDS:
        try:
            world = get_world(world_id, "SURFACE" if mode == "ORBIT" else mode or "SURFACE")
        except KeyError as error:
            raise ValueError("Unsupported altitude mode") from error
        if mode == "ORBIT" and mode in world.altitude_modes:
            return world.model_copy(update={"active_altitude_mode": mode})
    elif world_id.startswith("exo_"):
        world = await tap.compile(world_id)
    else:
        raise LookupError("Unknown world. Use a curated ID or a NASA search result.")
    if mode and mode != world.active_altitude_mode:
        raise ValueError(f"Unsupported altitude mode. Use {world.active_altitude_mode}.")
    return world


class RoverError(Exception):
    """A domain rejection must reach the caller even after a successful lookup."""
    offline_fallback = False


async def plan_route(world: WorldConfig, request: ScoutRequest) -> ScoutPlan:
    try:
        return await asyncio.to_thread(scout, world, request)
    except ValueError as error:
        failure = habitat_engine.deployment_failure(world, [])
        fix = f". {failure.required_fixes[0]}" if failure else ""
        raise RoverError(f"{error}{fix}") from error


class Context(Contract):
    world_id: Text | None = None
    altitude_mode: AltitudeMode | None = None


class Deployment(Context):
    item_id: StructureId
    current_structures: list[StructureId] | None = None
    position: Position | None = None


class Planting(Context):
    crop_id: CropId
    growing_method: GrowingMethod | None = None
    current_structures: list[StructureId] | None = None


class Telemetry(Context):
    structures: list[StructureId] | None = None
    crops: list[CropId] | None = None


class Scouting(Context):
    objective: Literal["SOLAR", "SHELTER", "BALANCED"]
    rover_x: float | None = None
    rover_z: float | None = None

    @model_validator(mode="after")
    def paired_coordinates(self):
        if (self.rover_x is None) != (self.rover_z is None):
            raise ValueError("Supply both rover coordinates in metres")
        return self


TOOLS = {
    "get_world_physics_summary": (Context, "Read atmospheric conditions, hazards and estimates."),
    "evaluate_structure": (Deployment, "Attempt to deploy one module."),
    "evaluate_crop": (Planting, "Attempt to grow a crop with the existing equipment."),
    "compute_base_telemetry": (Telemetry, "Check current or proposed base resources without building."),
    "scout_optimal_build_site": (Scouting, "Find a reachable pad and plan a rover route."),
}

DEFINITIONS = [
    {"type": "function", "function": {"name": name, "description": description,
                                      "parameters": schema.model_json_schema()}}
    for name, (schema, description) in TOOLS.items()
]


def failed(result: StructureOutcome | CropOutcome) -> bool:
    return bool(result.failure_reasons) or not (
        result.allowed if isinstance(result, StructureOutcome) else result.viable
    )


class MissionTools:
    def __init__(self, world: WorldConfig, state: MissionState):
        self.world = world
        self.state = state
        self.trace: list[ToolTrace] = []
        self.plan = None

    async def execute(self, name: str, args: Context) -> ToolTrace:
        world, state = self.world, self.state
        if args.world_id not in (None, world.world_id) or args.altitude_mode not in (
                None, world.active_altitude_mode):
            raise ValueError("Tool context differs from the active world")
        structures, crops = state.structures, state.crops
        if isinstance(args, (Deployment, Planting)) and args.current_structures not in (None, structures):
            raise ValueError("Tool inventory differs from the active mission")
        if isinstance(args, Scouting):
            if args.rover_x is not None and [args.rover_x, args.rover_z] != state.rover_pos:
                raise ValueError("Invalid rover origin")
            request = ScoutRequest(world_id=world.world_id, rover_pos=state.rover_pos,
                                   objective=args.objective)
            result = self.plan = await plan_route(world, request)
        elif isinstance(args, Telemetry):
            result = crop_engine.compute_base_telemetry(
                world, structures if args.structures is None else args.structures,
                crops if args.crops is None else args.crops)
        elif isinstance(args, Deployment):
            position = self.plan.best_site if self.plan else args.position
            if position is not None:
                grid_coords(*position)
                args = args.model_copy(update={"position": position})
            result = habitat_engine.evaluate_structure(world, args.item_id, structures, current_crops=crops)
            structures = [*structures, args.item_id]
        elif isinstance(args, Planting):
            result = crop_engine.evaluate_crop(world, args.crop_id, structures, args.growing_method,
                                               current_crops=crops)
            crops = [*crops, args.crop_id]
        else:
            result = WorldPhysicsSummary(**world.physics.model_dump(),
                                         boiling_point_k=boiling_point_k(world.physics.surface_pressure_atm))

        if isinstance(result, (StructureOutcome, CropOutcome)) and not failed(result):
            resources = crop_engine.compute_base_telemetry(world, structures, crops)
            self.state = state.model_copy(update={"structures": structures, "crops": crops,
                                                  "resources": resources})
        call = ToolTrace(name=name, arguments=args.model_dump(exclude_none=True), result=result)
        self.trace.append(call)
        return call
