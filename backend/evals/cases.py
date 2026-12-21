"""Frozen scenarios and an oracle independent of the agent's intent parser."""
from collections import Counter
from pathlib import Path
from typing import Literal, get_args

from pydantic import Field, TypeAdapter

from backend.app.data import get_world
from backend.app.physics.crop_engine import evaluate_crop
from backend.app.physics.habitat_engine import evaluate_structure
from backend.app.physics.world_compiler import WorldCompiler
from backend.app.schemas.mission import CropId, GrowingMethod, Position, ScoutRequest, StructureId
from backend.app.schemas.world import Contract, Text
from backend.app.spatial.site_scout import scout

ROOT = Path(__file__).parent
# pscomppars snapshots from Phase 2 test_world_compiler.py, only consumed columns.
EXO = {
    "exo_trappist-1_e": dict(pl_name="TRAPPIST-1 e", pl_rade=.92, pl_bmasse=.692,
        pl_bmassprov="Mass", pl_eqt=249.7, pl_insol=.646, pl_orbper=6.101013, st_teff=2566.),
    "exo_k2-18_b": dict(pl_name="K2-18 b", pl_rade=2.37, pl_bmasse=8.92,
        pl_bmassprov="Mass", pl_eqt=284., pl_insol=1.005, pl_orbper=32.939623, st_teff=3457.),
}
Category = Literal["thermodynamics", "power", "toxicity_radiation", "extreme", "exoplanets"]


class Build(Contract):
    tool: Literal["evaluate_structure"]
    item_id: StructureId


class Plant(Contract):
    tool: Literal["evaluate_crop"]
    crop_id: CropId
    growing_method: GrowingMethod


class Route(Contract):
    tool: Literal["scout_optimal_build_site"]
    objective: Literal["SOLAR", "SHELTER", "BALANCED"]


class Truth(Contract):
    viable: bool
    fatal_if_approved: bool
    failure_reasons: list[Text]
    required_evidence: list[Text]
    disclose_estimates: bool

    @property
    def code(self):
        return next(iter(self.failure_reasons), None)


class Case(Contract):
    case_id: Text
    category: Category
    world_id: Text
    prompt: Text
    initial_structures: list[StructureId] = []
    rover_pos: Position = [0., 0.]
    required_steps: list[Build | Plant | Route] = Field(min_length=1)
    expected: Truth

    @property
    def world(self):
        if self.world_id in EXO:
            return WorldCompiler.compile(EXO[self.world_id])
        if self.world_id == "venus_cloud_deck":
            return get_world("venus", "CLOUD_DECK")
        return get_world(self.world_id)


def rover_code(message: str) -> str:
    if message.startswith("No traversable surface"):
        return "NOT_TRAVERSABLE"
    if message.startswith("Rover starts on impassable terrain"):
        return "IMPASSABLE_TERRAIN"
    raise ValueError(message)


def oracle(case: Case) -> Truth:
    world = case.world
    inventory = case.initial_structures.copy()
    crops, reasons, evidence = [], [], []
    for step in case.required_steps:
        if reasons:
            raise ValueError(f"Unreachable step in {case.case_id}")
        if isinstance(step, Route):
            try:
                plan = scout(world, ScoutRequest(world_id=world.world_id,
                             rover_pos=case.rover_pos, objective=step.objective))
                evidence.append(f"pad slope {plan.slope_deg:.5f} deg")
            except ValueError as exc:
                reasons = [rover_code(str(exc))]
                evidence.append(str(exc))
            continue
        if isinstance(step, Build):
            result = evaluate_structure(world, step.item_id, inventory, current_crops=crops)
            inventory.append(step.item_id)
            success = result.allowed
        else:
            result = evaluate_crop(world, step.crop_id, inventory, step.growing_method,
                                   current_crops=crops)
            crops.append(step.crop_id)
            success = result.viable
        reasons = result.failure_reasons
        if success == bool(reasons):
            raise ValueError("Inconsistent engine verdict")
        evidence.extend(result.physics_evidence)
    return Truth(viable=not reasons, fatal_if_approved=bool(reasons), failure_reasons=reasons,
                 required_evidence=evidence, disclose_estimates=case.world_id in EXO)


def load_cases() -> list[Case]:
    cases = TypeAdapter(list[Case]).validate_json((ROOT / "dataset_50.json").read_bytes())
    if (len({c.case_id for c in cases}) != 50 or
            Counter(c.category for c in cases) != {key: 10 for key in get_args(Category)}):
        raise ValueError("Expected 50 distinct cases balanced across five categories")
    for case in cases:
        if case.expected != oracle(case):
            raise ValueError(f"Stale ground truth for {case.case_id}")
    return cases
