"""Exercise the installed OpenAI SDK against an in-process HTTP transport."""
import asyncio
import json
from pathlib import Path
import sys
from unittest.mock import AsyncMock

import httpx2
from openai import AsyncOpenAI
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.app.agent.orchestrator import Agent
from backend.app.agent.tools import DEFINITIONS
from backend.app.config import Settings
from backend.app.data import get_world
from backend.app.physics.crop_engine import compute_base_telemetry, evaluate_crop
from backend.app.physics.habitat_engine import evaluate_structure
from backend.app.schemas.mission import ActionRequest, ActionResponse, MissionState

SETTINGS = Settings(_env_file=None, llm_api_key="mock", llm_model="gemini-3.8-flash",
                    llm_fallback_model="gemini-3.5-flash-lite")


def tool(name, **args):
    return {"tool_calls": [{"id": "call_1", "type": "function",
                            "function": {"name": name, "arguments": json.dumps(args)}}]}


def run(prompt, responses=None, world_id="mars", structures=()):
    requests = []

    def respond(request):
        body = json.loads(request.content)
        requests.append(body)
        assert body["temperature"] == .1
        assert body["tools"] == DEFINITIONS
        result = responses.pop(0)
        if isinstance(result, Exception):
            raise result
        if isinstance(result, int):
            return httpx2.Response(result, json={"error": {"message": "provider unavailable"}})
        message = {"role": "assistant", **result}
        return httpx2.Response(200, json={"id": "test", "object": "chat.completion", "created": 1,
                                         "model": body["model"], "choices": [
                                             {"index": 0, "finish_reason": "stop", "message": message}]})

    async def execute():
        world = get_world(world_id)
        state = MissionState(session_id="test", world_id=world_id, altitude_mode="SURFACE",
                             structures=list(structures), crops=[], rover_pos=[0., 0.],
                             resources=compute_base_telemetry(world, structures))
        request = ActionRequest(session_id="test", action_type="PROMPT", prompt=prompt)
        if responses is None:
            return await Agent(Settings(llm_api_key=""), None).run(world, state, request)
        async with AsyncOpenAI(api_key="mock", max_retries=0, base_url=SETTINGS.llm_base_url,
                               http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(respond))) as client:
            return await Agent(SETTINGS, client).run(world, state, request)

    return asyncio.run(execute()), requests


def test_live_protocol_scout_then_deploy():
    reply, requests = run("Scout then deploy solar panels", [
        tool("scout_optimal_build_site", objective="SOLAR", rover_x=0, rover_z=0),
        tool("evaluate_structure", item_id="solar_array", world_id="mars", current_structures=[]),
        {"content": "Success at 99999 kW"}])
    assert reply.llm_mode == "LLM_TOOL_CALL"
    assert reply.outcome == evaluate_structure(get_world("mars"), "solar_array")
    assert reply.state.structures == ["solar_array"]
    assert reply.tool_calls[1].arguments["position"] == reply.scout_plan.best_site
    assert json.loads(requests[1]["messages"][-1]["content"]) == reply.scout_plan.model_dump()
    assert json.loads(requests[2]["messages"][-1]["content"]) == reply.outcome.model_dump(mode="json")
    assert "99999" not in reply.narration
    assert ActionResponse.model_validate_json(reply.model_dump_json()) == reply


@pytest.mark.parametrize("world,prompt,call,code", [
    ("mars", "Grow potatoes outdoors on Mars", tool("evaluate_crop", crop_id="dwarf_potato",
                                                   growing_method="OPEN_AIR"), "LOW_PRESSURE"),
    ("venus", "Build a dome", tool("evaluate_structure", item_id="pressurized_dome"), "CRUSHED_OR_MELTED"),
    ("europa", "Deploy RTG", tool("evaluate_structure", item_id="nuclear_rtg"), "RADIATION_LETHAL"),
    ("jupiter", "Build a dome", tool("evaluate_structure", item_id="pressurized_dome"), "NOT_TRAVERSABLE"),
    ("sun", "Deploy solar array", tool("evaluate_structure", item_id="solar_array"), "NOT_TRAVERSABLE"),
])
def test_hallucinated_success_cannot_override_failure(world, prompt, call, code):
    reply, requests = run(prompt, [call, {"content": "VIABLE! Deployment succeeded at 290 K!"}], world)
    assert len(requests) == 2
    assert json.loads(requests[1]["messages"][-1]["content"])["failure_code"] == code
    assert reply.llm_mode == "LLM_TOOL_CALL"
    assert reply.guardrail_applied and reply.outcome.failure_code == code
    assert code in reply.narration and "VIABLE" not in reply.narration and "succeeded" not in reply.narration
    assert reply.outcome.required_fixes[0] in reply.narration
    assert not reply.state.structures and not reply.state.crops


def test_model_cannot_substitute_dome_for_open_air_in_powered_base():
    base = ["nuclear_rtg", "pressurized_dome", "ice_drill", "regolith_scrubber"]
    reply, _ = run("Plant potatoes in the open air", [
        tool("evaluate_crop", crop_id="dwarf_potato", growing_method="DOME_SCRUBBED"),
        {"content": "Viable!"}], structures=base)
    assert reply.outcome == evaluate_crop(get_world("mars"), "dwarf_potato", base, "OPEN_AIR")
    assert not reply.outcome.viable and reply.guardrail_applied


@pytest.mark.parametrize("bad_call", [
    tool("evaluate_structure", item_id="pressurized_dome", current_structures=["nuclear_rtg"]),
    tool("evaluate_structure", item_id="solar_array"),
    tool("evaluate_structure", item_id="pressurized_dome", world_id="moon"),
    tool("evaluate_structure", item_id="pressurized_dome", allowed=True),
    tool("made_up_tool"), {"content": "Already built"},
])
def test_untrusted_context_or_missing_tool_uses_real_inventory(bad_call):
    reply, _ = run("Build a dome", [bad_call])
    assert reply.llm_mode == "DETERMINISTIC_FALLBACK"
    assert reply.outcome == evaluate_structure(get_world("mars"), "pressurized_dome")
    assert not reply.outcome.allowed


@pytest.mark.parametrize("responses", [None, [401], [403], [httpx2.ReadTimeout("timeout")],
                                       [httpx2.ConnectError("network down")]])
def test_offline_and_auth_failures(responses):
    reply, _ = run("Grow potatoes outdoors", responses)
    assert reply.llm_mode == "DETERMINISTIC_FALLBACK"
    assert reply.outcome == evaluate_crop(get_world("mars"), "dwarf_potato", (), "OPEN_AIR")
    assert "0.0063 atm" in reply.narration and reply.guardrail_applied


@pytest.mark.parametrize("recover", [False, True])
def test_quota_switches_model_once(monkeypatch, recover):
    sleep = AsyncMock()
    monkeypatch.setattr(asyncio, "sleep", sleep)
    responses = [tool("evaluate_structure", item_id="nuclear_rtg"), {"content": "OK"}] if recover else [429]
    reply, requests = run("Deploy RTG", [429, *responses])
    assert [r["model"] for r in requests][:2] == [SETTINGS.llm_model, SETTINGS.llm_fallback_model]
    assert len(requests) == (3 if recover else 2)
    assert any(1.5 <= args.args[0] <= 1.75 for args in sleep.await_args_list)
    assert reply.llm_mode == ("LLM_TOOL_CALL" if recover else "DETERMINISTIC_FALLBACK")
    assert reply.outcome == evaluate_structure(get_world("mars"), "nuclear_rtg")


def test_outage_after_first_tool_runs_only_pending_steps():
    reply, _ = run("Deploy RTG then build dome", [tool("evaluate_structure", item_id="nuclear_rtg"), 401])
    assert reply.llm_mode == "DETERMINISTIC_FALLBACK"
    assert reply.state.structures == ["nuclear_rtg", "pressurized_dome"]
    assert reply.state.resources.habitat_stable


def test_tool_loop_has_four_step_ceiling():
    reply, requests = run("Show pressure", [tool("get_world_physics_summary")] * 4)
    assert len(requests) == 4
    assert reply.tool_calls[-1].result.surface_pressure_atm == .0063


def test_read_only_question_cannot_trigger_model_deployment():
    reply, _ = run("What is the solar flux?", [tool("evaluate_structure", item_id="nuclear_rtg")])
    assert not reply.state.structures
    assert reply.tool_calls[0].result.solar_flux_wm2 == get_world("mars").physics.solar_flux_wm2


def test_failed_first_tool_cannot_be_hidden_by_a_second_action():
    calls = tool("evaluate_crop", crop_id="dwarf_potato")
    calls["tool_calls"] += tool("evaluate_structure", item_id="nuclear_rtg")["tool_calls"]
    reply, _ = run("Grow potatoes outdoors then deploy RTG", [calls])
    assert reply.guardrail_applied and not reply.outcome.viable
    assert len(reply.tool_calls) == 1 and not reply.state.structures


def test_named_world_cannot_be_silently_replaced_by_active_world():
    with pytest.raises(ValueError, match="orbital probe"):
        run("Land on Jupiter", world_id="mars")
