import asyncio
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
from openai import BadRequestError
from openai.types.chat import ChatCompletionMessage
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend.app.config import Settings
from backend.evals.arms import Pacer, evaluate
from backend.evals.cases import load_cases
from backend.evals.run_eval import run


def reply(**arguments):
    calls = [dict(id="test", type="function", function=dict(
        name="evaluate_structure", arguments=json.dumps(arguments)))] if arguments else None
    message = ChatCompletionMessage(role="assistant", content="private text", tool_calls=calls)
    return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason="stop")],
                           model="fixture", usage=None)


@pytest.mark.parametrize("case_id,responses,reason,detail", [
    ("EH10", [reply(item_id="nuclear_rtg"), reply()], "incomplete_plan", "ice_drill"),
    ("EH11", [reply()], "no_tool_calls", "finish_reason"),
    ("EH12", [reply(item_id="solar_array", current_structures=[])],
     "execute_error", "Tool inventory differs"),
    ("EH14", [reply(item_id="battery_bank")], "validate_error", "Unexpected structure"),
    ("EH14", [reply(item_id="invalid")], "validate_error", "literal_error"),
    ("EH11", [BadRequestError("private text", response=httpx.Response(
        400, request=httpx.Request("POST", "https://example.invalid")), body=None)],
     "provider_error", '"status": 400'),
])
def test_diagnostics_preserve_grounding(case_id, responses, reason, detail):
    case = next(c for c in load_cases() if c.case_id == case_id)
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
        create=AsyncMock(side_effect=responses))))
    events = []
    turn = asyncio.run(evaluate(case, "agent", Settings(_env_file=None), client, Pacer(0),
                                diagnostic=lambda event, **fields: events.append((event, fields))))
    assert turn.execution_mode == "offline_fallback" and turn.grounded
    assert events[-1][0] == "fallback" and events[-1][1]["reason"] == reason
    assert detail in json.dumps(events) and "private text" not in json.dumps(events)


def test_isolated_selection(tmp_path):
    args = SimpleNamespace(mode="mock", output_dir=tmp_path, diagnose_agent=["EH10", "EH11", "EH12", "EH14"],
                           delay=0, concurrency=1)
    for name in ("latest_report.json", "mock_smoke.json", "mock-existing.jsonl"):
        (tmp_path / name).write_bytes(b"keep")
    for _ in range(2):
        asyncio.run(run(args))
    logs = list(tmp_path.glob("diagnostic-mock-*.jsonl"))
    assert len(logs) == 2
    for log in logs:
        events = [json.loads(line) for line in log.read_text().splitlines()]
        assert [e["case_id"] for e in events if e["event"] == "result"] == args.diagnose_agent
    args.diagnose_agent = ["EH10", "EH99"]
    with pytest.raises(ValueError, match="EH99"):
        asyncio.run(run(args))
    assert len(list(tmp_path.iterdir())) == 5
    assert all(path.read_bytes() == b"keep" for path in tmp_path.iterdir() if path not in logs)
