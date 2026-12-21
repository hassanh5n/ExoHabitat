from fastapi import APIRouter, Request

from ..agent.tools import resolve_world
from ..schemas.mission import (
    ActionRequest, ActionResponse, AgentRequest, AgentResponse, MissionState, SessionRequest,
)

router = APIRouter()


@router.post("/mission/session")
async def session(request: Request, body: SessionRequest) -> MissionState:
    world = await resolve_world(request.app.state.tap, body.world_id, body.altitude_mode)
    return await request.app.state.missions.create(world)


@router.post("/mission/action")
@router.post("/simulate")
async def action(request: Request, body: ActionRequest) -> ActionResponse | AgentResponse:
    return await request.app.state.missions.act(body)


@router.post("/agent/chat")
@router.post("/agent/command")
async def command(request: Request, body: AgentRequest) -> ActionResponse | AgentResponse:
    return await request.app.state.missions.act(ActionRequest(action_type="COMMAND", **body.model_dump()))
