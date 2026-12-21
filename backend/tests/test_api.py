"""Phase 3 ASGI tests. SQLite, SDK and physics are real. Remote HTTP is mocked."""
import asyncio
import json
from pathlib import Path
import sqlite3
import sys
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient
import httpx
import httpx2
from openai import AsyncOpenAI
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.app import main
from backend.app.config import Settings
from backend.app.data.nasa_tap_client import TAP_URL
from backend.app.schemas.mission import ActionResponse, AgentResponse, MissionState, ScoutPlan
from backend.app.schemas.world import ExoplanetSearchHit, WorldConfig, WorldSummary


@pytest.fixture
def settings(tmp_path):
    return Settings(_env_file=None, sqlite_path=str(tmp_path / "api.sqlite"), llm_api_key="",
                    cors_origins="http://localhost:3000,https://mission.vercel.app")


@pytest.fixture
def client(settings):
    with TestClient(main.create_app(settings)) as session:
        yield session


def new_session(client, world_id="mars", mode="SURFACE"):
    response = client.post("/api/mission/session", json={"world_id": world_id, "altitude_mode": mode})
    assert response.status_code == 200, response.text
    return MissionState.model_validate_json(response.content).session_id


def test_lifespan_openapi_health_cors_and_curated(settings):
    app = main.create_app(settings)
    with TestClient(app) as client:
        assert client.get("/api/health").json() == {
            "status": "ok", "llm_configured": False, "cached_worlds": 0}
        assert set(client.get("/openapi.json").json()["paths"]) == {
            "/api/health", "/api/worlds/curated", "/api/worlds/search", "/api/worlds/compile",
            "/api/mission/session", "/api/mission/action", "/api/scout/analyze", "/api/scout",
            "/api/simulate", "/api/agent/chat", "/api/agent/command",
            "/api/evals/report", "/api/evals/latest"}
        for origin in ("http://localhost:3000", "https://mission.vercel.app"):
            cors = client.options("/api/mission/action", headers={"Origin": origin,
                                  "Access-Control-Request-Method": "POST"})
            assert cors.headers["access-control-allow-origin"] == origin
        assert "access-control-allow-origin" not in client.get(
            "/api/health", headers={"Origin": "https://unrelated.vercel.app"}).headers
        worlds = [WorldSummary.model_validate(w) for w in client.get("/api/worlds/curated").json()]
        assert {w.world_id for w in worlds} == {"mars", "moon", "titan", "venus", "europa", "sun", "jupiter"}
        for w in worlds:
            for mode in w.altitude_modes:
                compiled = client.post("/api/worlds/compile", json={"world_id": w.world_id,
                                                                    "altitude_mode": mode})
                assert WorldConfig.model_validate_json(compiled.content).active_altitude_mode == mode
    assert app.state.tap.http.is_closed
    for db in (app.state.tap.db, app.state.missions.db):
        with pytest.raises(ValueError):
            asyncio.run(db.execute_fetchall("SELECT 1"))


def test_session_actions_persist_on_restart_and_log(settings):
    with TestClient(main.create_app(settings)) as client:
        sid = new_session(client)
        for item in ["nuclear_rtg", "pressurized_dome", "ice_drill", "regolith_scrubber"]:
            res = client.post("/api/mission/action", json=dict(session_id=sid, action_type="BUILD",
                                                               position=[0, 0], item_id=item))
            reply = ActionResponse.model_validate_json(res.content)
            assert reply.outcome.allowed and reply.llm_mode == "DETERMINISTIC_FALLBACK"
    with TestClient(main.create_app(settings)) as client:
        reply = client.post("/api/simulate", json=dict(session_id=sid, action_type="PLANT",
                                                        item_id="dwarf_potato"))
        planted = ActionResponse.model_validate_json(reply.content)
        assert planted.outcome.viable and planted.state.resources.growing_crops == ["dwarf_potato"]
        reply = client.post("/api/agent/chat", json=dict(session_id=sid, prompt="Grow potatoes outdoors"))
        failed = ActionResponse.model_validate_json(reply.content)
        assert failed.guardrail_applied and not failed.outcome.viable and failed.state == planted.state
        info = client.post("/api/agent/command", json=dict(session_id=sid, prompt="Show base telemetry"))
        assert AgentResponse.model_validate_json(info.content).tool_calls[0].result == planted.state.resources
    with sqlite3.connect(settings.sqlite_path) as db:
        logs = db.execute("SELECT tool_calls_json, outcome_json, llm_mode FROM action_logs ORDER BY id").fetchall()
    assert len(logs) == 7
    assert json.loads(logs[-2][0])[0]["result"] == failed.outcome.model_dump(mode="json")
    assert json.loads(logs[-2][1]) == failed.model_dump(mode="json")
    assert logs[-2][2] == "DETERMINISTIC_FALLBACK"


@pytest.mark.parametrize("path", ["/api/scout", "/api/scout/analyze"])
def test_scout_path_and_domain_errors(client, path):
    def scout(world, pos=None):
        return client.post(path, json=dict(world_id=world, rover_pos=pos or [0, 0], objective="SOLAR"))
    result = ScoutPlan.model_validate_json(scout("mars").content)
    assert result.path_waypoints[-1] == result.best_site
    for world in ("jupiter", "sun", "venus", "venus_surface", "venus_cloud_deck"):
        response = scout(world)
        assert response.status_code == 422 and "traversable" in response.json()["detail"]
    assert scout("mars", [105, 0]).status_code == 422


@pytest.mark.parametrize("world,mode,failure", [
    ("jupiter", "ORBIT", "NOT_TRAVERSABLE"), ("sun", "SURFACE", "NOT_TRAVERSABLE"),
    ("venus_surface", "SURFACE", "CRUSHED_OR_MELTED"),
    ("venus_cloud_deck", "CLOUD_DECK", "AEROSTAT_REQUIRED"),
])
def test_forbidden_rover_and_structure_diagnostics(client, world, mode, failure):
    sid = new_session(client, world, mode)
    response = client.post("/api/agent/chat", json=dict(session_id=sid, prompt="Drive the rover"))
    assert response.status_code == 422 and response.json()["code"] == "INVALID_ACTION"
    body = dict(session_id=sid, action_type="BUILD", item_id="pressurized_dome")
    reply = ActionResponse.model_validate_json(client.post("/api/mission/action", json=body).content)
    assert reply.outcome.failure_code == failure and not reply.outcome.allowed
    assert reply.guardrail_applied and not reply.state.structures


@pytest.mark.parametrize("planet,radius,mode", [("TRAPPIST-1 e", .92, "SURFACE"), ("K2-18 b", 2.37, "ORBIT")])
def test_search_compile_and_session_use_cached_nasa_data(client, monkeypatch, planet, radius, mode):
    calls = []

    async def fetch(url, *, params, timeout):
        assert url == TAP_URL and planet.upper() in params["query"].upper()
        calls.append(params)
        return httpx.Response(200, request=httpx.Request("GET", url), json=[
            dict(pl_name=planet, hostname=planet[:-2], pl_rade=radius, pl_eqt=250)])
    monkeypatch.setattr(client.app.state.tap.http, "get", fetch)
    hits = client.get("/api/worlds/search", params={"q": planet}).json()
    hit = ExoplanetSearchHit.model_validate(hits[0])
    config = client.post("/api/worlds/compile", json={"world_id": hit.world_id})
    world = WorldConfig.model_validate_json(config.content)
    assert world.active_altitude_mode == mode and world.data_provenance == "NASA_EXOPLANET_TAP"
    assert client.get("/api/health").json()["cached_worlds"] == 1
    sid = new_session(client, hit.world_id, mode)
    reply = client.post("/api/agent/command", json=dict(session_id=sid, prompt="Show pressure")).json()
    assert "Estimated fields" in reply["narration"]
    assert reply["tool_calls"][0]["result"]["temp_mean_k"] == 250
    scout = client.post("/api/scout", json=dict(world_id=hit.world_id, rover_pos=[0, 0], objective="BALANCED"))
    if mode == "ORBIT":
        assert world.body_class == "SUB_NEPTUNE" and scout.status_code == 422
        deployment = client.post("/api/agent/chat", json=dict(session_id=sid, prompt="Deploy solar array"))
        assert deployment.json()["outcome"]["failure_code"] == "NOT_TRAVERSABLE"
    else:
        assert scout.status_code == 200
    assert len(calls) == 1


def test_existing_crop_lights_count_toward_each_new_action(client):
    sid = new_session(client)

    def apply_item(item):
        body = dict(session_id=sid, item_id=item, action_type="PLANT" if item == "dwarf_wheat" else "BUILD")
        return ActionResponse.model_validate_json(client.post("/api/mission/action", json=body).content)

    for item in ["nuclear_rtg", "pressurized_dome", "ice_drill", "regolith_scrubber"]:
        assert apply_item(item).outcome.allowed
    for _ in range(4):
        planted = apply_item("dwarf_wheat")
        assert planted.outcome.viable
    assert planted.state.resources.net_power_kw == 0
    for item in ["dwarf_wheat", "battery_bank"]:
        failed = apply_item(item)
        assert failed.outcome.failure_code == "INSUFFICIENT_POWER"
        assert failed.state == planted.state


def test_structured_errors(client, monkeypatch):
    monkeypatch.setattr(client.app.state.tap.http, "get", AsyncMock(side_effect=httpx.ReadTimeout("timeout")))
    assert client.get("/api/worlds/search?q=Mars").status_code == 503
    assert client.get("/api/worlds/search?q=%27").status_code == 422
    assert client.get("/api/worlds/search").json()["code"] == "INVALID_REQUEST"
    assert client.post("/api/worlds/compile", json={"world_id": "fake"}).status_code == 404
    assert client.post("/api/worlds/compile", json={"world_id": "moon", "altitude_mode": "ORBIT"}).status_code == 422
    assert client.post("/api/mission/action", json=dict(session_id="gone", action_type="BUILD")).status_code == 404
    for body in ({"action_type": "BUILD"}, {"action_type": "PLANT", "item_id": "solar_array"},
                 {"action_type": "BUILD", "item_id": "unknown"}, {"action_type": "AI", "invented": 1}):
        response = client.post("/api/mission/action", json=dict(session_id=new_session(client), **body))
        assert response.status_code == 422 and response.json()["detail"]


def test_concurrent_commands_cannot_lose_a_committed_action(client, monkeypatch):
    sid = new_session(client)
    agent = client.app.state.missions.agent
    execute = agent.run
    ready = asyncio.Barrier(2)

    async def overlap(*args, **kwargs):
        await asyncio.wait_for(ready.wait(), timeout=5)
        return await execute(*args, **kwargs)

    monkeypatch.setattr(agent, "run", overlap)

    async def submit():
        transport = httpx.ASGITransport(app=client.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as api:
            return await asyncio.gather(*[
                api.post("/api/mission/action", json=dict(session_id=sid, action_type="BUILD", item_id=item))
                for item in ("solar_array", "nuclear_rtg")])

    responses = client.portal.call(submit)
    success, conflict = sorted(responses, key=lambda r: r.status_code)
    assert success.status_code == 200
    assert conflict.status_code == 409 and conflict.json()["code"] == "SESSION_CONFLICT"
    monkeypatch.setattr(agent, "run", execute)
    state = client.post("/api/agent/chat", json=dict(session_id=sid, prompt="Show telemetry")).json()["state"]
    assert state == success.json()["state"]


@pytest.mark.parametrize("quota", [True, False])
def test_prompt_route_sdk_and_plan_cache(settings, monkeypatch, quota):
    calls = []

    def submit(request):
        assert str(request.url) == settings.llm_base_url + "chat/completions"
        assert request.headers["Authorization"] == "Bearer fake-key"
        calls.append(json.loads(request.content))
        if quota:
            return httpx2.Response(429, json={"error": {"message": "quota"}})
        message = {"role": "assistant", "content": "Potatoes survived!"}
        if len(calls) == 1:
            message["tool_calls"] = [{"id": "1", "type": "function", "function": {
                "name": "evaluate_crop", "arguments": '{"crop_id":"dwarf_potato","growing_method":"OPEN_AIR"}'}}]
        return httpx2.Response(200, json={"id": "1", "model": settings.llm_model, "created": 1,
                                         "object": "chat.completion", "choices": [
                                             {"index": 0, "finish_reason": "stop", "message": message}]})

    def sdk(**kwargs):
        assert kwargs["max_retries"] == 0
        return AsyncOpenAI(**kwargs, http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(submit)))

    monkeypatch.setattr(main, "AsyncOpenAI", sdk)
    settings.llm_api_key = main.Settings(llm_api_key="fake-key").llm_api_key
    with TestClient(main.create_app(settings)) as client:
        assert client.get("/api/health").json()["llm_configured"]
        sid = new_session(client)
        for _ in range(1 if quota else 2):
            response = client.post("/api/mission/action", json=dict(
                session_id=sid, action_type="PROMPT", prompt="Plant potatoes outdoors"))
            reply = ActionResponse.model_validate_json(response.content)
            assert not reply.outcome.viable and "survived" not in reply.narration
            assert reply.llm_mode == ("DETERMINISTIC_FALLBACK" if quota else "LLM_TOOL_CALL")
        assert len(calls) == 2
        if quota:
            assert calls[-1]["model"] == settings.llm_fallback_model
