"""Optimistic concurrency across slow provider calls, atomic state and audit writes."""
import asyncio
from datetime import UTC, datetime
from hashlib import sha256
import json
from time import monotonic
from uuid import uuid4

import aiosqlite

from ..agent.orchestrator import Agent
from ..agent.tools import resolve_world
from ..data.nasa_tap_client import NasaTapClient
from ..physics.crop_engine import compute_base_telemetry
from ..schemas.mission import ActionRequest, AgentResponse, MissionState
from ..schemas.world import WorldConfig
from .database import TTL


class SessionConflict(Exception):
    pass


class Missions:
    def __init__(self, db: aiosqlite.Connection, tap: NasaTapClient, agent: Agent):
        self.db, self.tap, self.agent = db, tap, agent
        self.lock = asyncio.Lock()

    async def create(self, world: WorldConfig) -> MissionState:
        state = MissionState(session_id=uuid4().hex, world_id=world.world_id,
                             altitude_mode=world.active_altitude_mode,
                             structures=[], crops=[], rover_pos=[0., 0.],
                             resources=compute_base_telemetry(world))
        async with self.lock:
            await self.db.execute(
                "INSERT INTO mission_sessions VALUES (?, ?, ?, ?, ?)",
                (state.session_id, state.world_id, state.altitude_mode, state.model_dump_json(),
                 datetime.now(UTC).isoformat()))
            await self.db.commit()
        return state

    async def act(self, request: ActionRequest) -> AgentResponse:
        start = monotonic()
        async with self.lock:
            async with self.db.execute(
                    "SELECT state_json, updated_at FROM mission_sessions WHERE session_id = ?",
                    (request.session_id,)) as cursor:
                row = await cursor.fetchone()
        if not row:
            raise LookupError("Mission session not found")
        state = MissionState.model_validate_json(row[0])
        world = await resolve_world(self.tap, state.world_id, state.altitude_mode)
        key = sha256((world.model_dump_json() + row[0] + request.model_dump_json()).encode()).hexdigest()
        plan = None
        if request.prompt and self.agent.client:
            async with self.lock:
                async with self.db.execute(
                        "SELECT plan_json FROM agent_plans WHERE cache_key = ? AND created_at > ?",
                        (key, (datetime.now(UTC) - TTL).isoformat())) as cursor:
                    cached = await cursor.fetchone()
            if cached:
                plan = json.loads(cached[0])
        reply = await self.agent.run(world, state, request, cached_plan=plan)
        latency_ms = round((monotonic() - start) * 1000)
        now = datetime.now(UTC)
        calls = [call.model_dump(mode="json") for call in reply.tool_calls]
        async with self.lock:
            try:
                cursor = await self.db.execute(
                    """UPDATE mission_sessions SET state_json = ?, updated_at = ?
                       WHERE session_id = ? AND updated_at = ?""",
                    (reply.state.model_dump_json(), now.isoformat(), state.session_id, row[1]))
                if cursor.rowcount != 1:
                    raise SessionConflict("Mission changed during this command. Retry with current state.")
                await self.db.execute(
                    """INSERT INTO action_logs (session_id, user_input, tool_calls_json, outcome_json,
                       latency_ms, llm_mode, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (state.session_id, request.prompt or request.model_dump_json(), json.dumps(calls),
                     reply.model_dump_json(), latency_ms, reply.llm_mode, now.isoformat()))
                if not plan and reply.llm_mode == "LLM_TOOL_CALL" and reply.state == state:
                    await self.db.execute("DELETE FROM agent_plans WHERE created_at <= ?",
                                          ((now - TTL).isoformat(),))
                    await self.db.execute("INSERT OR REPLACE INTO agent_plans VALUES (?, ?, ?)",
                                          (key, json.dumps([(c["name"], c["arguments"]) for c in calls]),
                                           now.isoformat()))
                await self.db.commit()
            except BaseException:
                await self.db.rollback()
                raise
        return reply
