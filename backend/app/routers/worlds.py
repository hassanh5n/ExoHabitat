from typing import Annotated

from fastapi import APIRouter, Query, Request

from ..agent.tools import resolve_world
from ..data import curated_worlds
from ..schemas.world import CompileRequest, ExoplanetSearchHit, HealthResponse, WorldConfig, WorldSummary

router = APIRouter()


@router.get("/health")
async def health(request: Request) -> HealthResponse:
    state = request.app.state
    async with state.tap.db.execute("SELECT COUNT(*) FROM worlds_cache") as cursor:
        count, = await cursor.fetchone()
    return HealthResponse(status="ok", llm_configured=state.missions.agent.client is not None,
                          cached_worlds=count)


@router.get("/worlds/curated")
async def curated() -> list[WorldSummary]:
    return curated_worlds()


@router.get("/worlds/search")
async def search(request: Request, q: Annotated[str, Query(min_length=1, max_length=80)]) -> list[ExoplanetSearchHit]:
    return await request.app.state.tap.search(q)


@router.post("/worlds/compile")
async def compile_world(request: Request, body: CompileRequest) -> WorldConfig:
    return await resolve_world(request.app.state.tap, body.world_id, body.altitude_mode)
