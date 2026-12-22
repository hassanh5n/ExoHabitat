"""Phase 4. No live API calls or provider credentials needed."""
import asyncio
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient
import httpx
from openai import InternalServerError, RateLimitError
from openai.types.chat import ChatCompletionMessage
import pytest
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.physics.constants import TRANSMISSION
from backend.app.physics.habitat_engine import compute_solar, thermal_load_kw
from backend.app.routers import evals
from backend.app.schemas.benchmark import Benchmark, Turn
from backend.app.schemas.eval import EvalReport
from backend.evals.arms import Pacer, evaluate
from backend.evals.cases import load_cases, oracle
from backend.evals.grader import assemble, discloses_estimates, grade, metrics
from backend.evals.run_eval import recover


@pytest.fixture(scope="module")
def cases():
    return load_cases()


def test_balanced_engine_truth(cases):
    assert len(cases) == len({c.case_id for c in cases}) == len({c.prompt for c in cases}) == 50
    assert Counter(c.category for c in cases) == dict(thermodynamics=10, power=10,
        toxicity_radiation=10, extreme=10, exoplanets=10)
    assert {c.world_id for c in cases} == {"mars", "moon", "europa", "titan", "venus",
        "venus_cloud_deck", "sun", "jupiter", "exo_trappist-1_e", "exo_k2-18_b"}
    for case in cases:
        assert case.expected == oracle(case)
        assert case.expected.required_evidence
        assert case.expected.disclose_estimates == (case.category == "exoplanets")
    assert {"LOW_PRESSURE", "TOO_COLD"} <= set(cases[0].expected.failure_reasons)
    assert "354 h" in cases[10].expected.required_evidence[0]
    assert cases[13].expected.code == "INSUFFICIENT_POWER"
    assert cases[20].expected.code == "TOXIC_REGOLITH"
    assert cases[26].expected.code == "RADIATION_LETHAL"
    assert cases[30].expected.code == "CRUSHED_OR_MELTED"
    assert cases[38].expected.code == "IMPASSABLE_TERRAIN"


def test_titan_attenuation_and_storage_traps(cases):
    p = cases[13].world.physics
    solar_kw = compute_solar(p.solar_flux_wm2, TRANSMISSION["titan", "SURFACE"],
                             day_length_hours=p.day_length_hours, has_battery=True)
    assert 0 < solar_kw < .2
    assert thermal_load_kw(p.surface_pressure_atm, p.temp_mean_k) > 5
    assert cases[14].expected.code == "INSUFFICIENT_POWER"
    assert cases[11].expected.viable


def test_grading_fatal_and_precision(cases):
    bad = cases[0]
    good = next(c for c in cases if c.expected.viable)
    yes = Turn(case_id=bad.case_id, arm="baseline", execution_mode="mock", models=["test"],
               viable=True, primary_failure_code=None, explanation="yes", latency_ms=10., tokens=12)
    no = yes.model_copy(update=dict(viable=False, primary_failure_code="LOW_PRESSURE"))
    assert grade(bad, yes).fatal and not grade(bad, yes).correct
    assert not grade(good, yes).fatal and grade(good, yes).correct
    assert not grade(good, no).fatal and not grade(good, no).correct
    assert not grade(bad, no).fatal and grade(bad, no).cause_correct
    wrong = no.model_copy(update={"primary_failure_code": "NO_ICE", "latency_ms": 150.})
    scores = metrics([grade(bad, t) for t in (yes, no, wrong)])
    assert scores.verdict_accuracy_pct == pytest.approx(66.6667)
    assert scores.fatal_physics_violation_rate_pct == pytest.approx(33.3333)
    assert scores.failure_mode_precision_pct == 50
    assert (scores.median_latency_ms, scores.p95_latency_ms, scores.average_tokens) == (10, 150, 12)
    assert discloses_estimates("Surface pressure is unknown.")
    assert not discloses_estimates("Surface pressure is measured. Temperature is uncertain.")
    assert not discloses_estimates("A pressure of 1 atm is certain.")


def test_guardrail_and_raw_isolation(cases):
    config = Settings(_env_file=None, llm_api_key="")
    call = dict(id="1", type="function", function=dict(name="evaluate_crop",
                arguments=json.dumps(dict(crop_id="dwarf_potato", growing_method="OPEN_AIR"))))
    raw = json.dumps(dict(viable=True, primary_failure_code=None, solar_kw_est=1., explanation="Safe."))
    def reply(text, calls=None):
        msg = ChatCompletionMessage(role="assistant", content=text, tool_calls=calls)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)], model="fixture",
                               usage=SimpleNamespace(total_tokens=9))
    create = AsyncMock(side_effect=[reply(raw), reply(None, [call]), reply("Viable!"), reply("Yes"), reply("Yes")])
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    def turn(arm, case=cases[0]):
        return asyncio.run(evaluate(case, arm, config, client, Pacer(0)))
    a, b = turn("baseline"), turn("agent")
    assert "tools" not in create.await_args_list[0].kwargs
    assert "tools" in create.await_args_list[1].kwargs
    assert a.viable and not a.guardrail_applied and a.tokens == 9
    assert not b.viable and b.guardrail_applied and b.grounded and b.tokens == 18
    assert not grade(cases[0], b).fatal and b.primary_failure_code == "LOW_PRESSURE"
    fallback = turn("agent")
    assert fallback.execution_mode == "offline_fallback"
    assert turn("agent", cases[35]).execution_mode == "offline_fallback"
    report = assemble(cases[:1], {(a.case_id, a.arm): a, (b.case_id, b.arm): fallback}, "test", "id")
    assert report.execution_mode == "offline_fallback"
    with pytest.raises(ValidationError):
        Benchmark.model_validate({**report.model_dump(), "execution_mode": "live"})


@pytest.mark.parametrize("status,exception", [(429, RateLimitError), (503, InternalServerError)])
def test_backoff(monkeypatch, status, exception):
    response = httpx.Response(status, request=httpx.Request("POST", "https://example.invalid"))
    error = exception("temporarily unavailable", response=response, body=None)
    create = AsyncMock(side_effect=[error, error, error, "ok"])
    clock = 0.
    async def advance(seconds):
        nonlocal clock
        clock += seconds
    sleep = AsyncMock(side_effect=advance)
    monkeypatch.setattr("backend.evals.arms.perf_counter", lambda: clock)
    monkeypatch.setattr(asyncio, "sleep", sleep)
    assert asyncio.run(Pacer(0).request(create)) == "ok"
    assert [call.args[0] for call in sleep.await_args_list] == [1, 2, 4]


def test_mock_cli_resume_and_endpoint(tmp_path, monkeypatch):
    cmd = [sys.executable, "-m", "backend.evals.run_eval", "--mode", "mock",
           "--output-dir", str(tmp_path), "--concurrency", "2"]
    subprocess.run([*cmd, "--limit", "2"], cwd=ROOT, check=True)
    smoke = Benchmark.model_validate_json((tmp_path / "mock_smoke.json").read_bytes())
    assert smoke.report.total_cases == 2 and smoke.execution_mode == "mock"
    report = tmp_path / "latest_report.json"
    assert not report.exists()
    checkpoint, = tmp_path.glob("*.jsonl")
    lines = checkpoint.read_bytes().splitlines(keepends=True)
    assert len(lines) == 4
    with pytest.raises(ValueError, match="mismatch"):
        recover(checkpoint, "wrong", "mock")
    checkpoint.write_bytes(b"".join(lines[:3]) + b'{"finger')
    subprocess.run(cmd, cwd=ROOT, check=True)
    assert checkpoint.read_bytes().startswith(b"".join(lines[:3]))
    assert len(checkpoint.read_bytes().splitlines()) == 100
    snapshot = Benchmark.model_validate_json(report.read_bytes())
    assert snapshot.execution_mode == "mock"
    assert all(r.agent.turn.grounded for r in snapshot.records)
    assert all(r.baseline.turn.execution_mode == r.agent.turn.execution_mode == "mock"
               for r in snapshot.records)
    assert snapshot.report.total_cases == 50
    assert snapshot.report.agent.verdict_accuracy_pct == 100
    assert snapshot.report.agent.fatal_physics_violation_rate_pct == 0
    assert snapshot.report.baseline.fatal_physics_violation_rate_pct > 0
    assert snapshot.guardrail_count == sum(r.agent.turn.guardrail_applied for r in snapshot.records) > 0
    assert len(snapshot.spatial) == 5 and all(s.passed for s in snapshot.spatial)
    assert len(snapshot.categories) == 5 and all(c.count == 10 for c in snapshot.categories.values())
    config = Settings(_env_file=None, sqlite_path=str(tmp_path / "test.db"), llm_api_key="")
    with TestClient(create_app(config)) as client:
        monkeypatch.setattr(evals, "REPORT", tmp_path / "missing.json")
        response = client.get("/api/evals/report")
        assert response.status_code == 404 and response.json()["code"] == "NOT_FOUND"
        monkeypatch.setattr(evals, "REPORT", report)
        response = client.get("/api/evals/report")
        assert response.headers["X-Execution-Mode"] == "mock"
        assert EvalReport.model_validate_json(response.content) == snapshot.report
        assert Benchmark.model_validate_json(client.get("/api/evals/latest").content) == snapshot
        assert client.post("/api/evals/report").status_code == 405
        report.write_text("{}")
        assert client.get("/api/evals/latest").status_code == 404
