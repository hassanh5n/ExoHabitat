from contextlib import AsyncExitStack, asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from openai import AsyncOpenAI

from .agent.orchestrator import Agent
from .agent.tools import RoverError
from .config import Settings
from .data.nasa_tap_client import NasaTapClient, TapError
from .db.database import database
from .db.missions import Missions, SessionConflict
from .routers import evals, mission, scout, worlds
from .schemas.world import Contract, Text


class ErrorResponse(Contract):
    code: Text
    detail: Text


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with AsyncExitStack() as stack:
            # Separate connections prevent TAP commits splitting a mission transaction.
            db = await stack.enter_async_context(database(settings.sqlite_path))
            cache = await stack.enter_async_context(database(settings.sqlite_path))
            http = await stack.enter_async_context(httpx.AsyncClient())
            client = None
            if settings.api_key:
                client = await stack.enter_async_context(AsyncOpenAI(
                    api_key=settings.api_key, base_url=settings.llm_base_url, timeout=3.5, max_retries=0))
            app.state.tap = NasaTapClient(cache, http)
            app.state.missions = Missions(db, app.state.tap, Agent(settings, client))
            yield

    app = FastAPI(title="ExoHabitat", version="1.0", lifespan=lifespan)
    app.add_middleware(CORSMiddleware,
                       allow_origins=[o.strip().rstrip("/") for o in settings.cors_origins.split(",")],
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type"],
                       expose_headers=["X-Execution-Mode"])

    def error(status: int, code: str, detail: str) -> JSONResponse:
        return JSONResponse(ErrorResponse(code=code, detail=detail).model_dump(), status_code=status)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        first = exc.errors()[0]
        field = ".".join(map(str, first["loc"]))
        return error(422, "INVALID_REQUEST", f"{field}: {first['msg']}")

    @app.exception_handler(RoverError)
    @app.exception_handler(ValueError)
    async def invalid_action(request: Request, exc: ValueError | RoverError):
        return error(422, "INVALID_ACTION", str(exc))

    @app.exception_handler(LookupError)
    async def not_found(request: Request, exc: LookupError):
        return error(404, "NOT_FOUND", str(exc))

    @app.exception_handler(SessionConflict)
    async def conflict(request: Request, exc: SessionConflict):
        return error(409, "SESSION_CONFLICT", str(exc))

    @app.exception_handler(TapError)
    async def unavailable(request: Request, exc: TapError):
        return error(503, "TAP_UNAVAILABLE", "NASA TAP unavailable. Try a curated world.")

    for router in (worlds.router, mission.router, scout.router, evals.router):
        app.include_router(router, prefix="/api", responses={
            status: {"model": ErrorResponse} for status in (404, 409, 422, 503)})
    return app


app = create_app()
