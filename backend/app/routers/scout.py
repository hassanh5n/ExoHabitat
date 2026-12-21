from fastapi import APIRouter, Request

from ..agent.tools import plan_route, resolve_world
from ..schemas.mission import ScoutPlan, ScoutRequest

router = APIRouter()


@router.post("/scout")
@router.post("/scout/analyze")
async def analyze(request: Request, body: ScoutRequest) -> ScoutPlan:
    world = await resolve_world(request.app.state.tap, body.world_id)
    return await plan_route(world, body.model_copy(update={"world_id": world.world_id}))
