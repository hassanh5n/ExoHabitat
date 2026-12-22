"""Run from the repository root with backend\\.venv\\Scripts\\python.exe -m backend.evals.run_eval."""
import argparse
import asyncio
from contextlib import AsyncExitStack
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile

import httpx
from openai import APITimeoutError, AsyncOpenAI, OpenAIError
from pydantic import ValidationError

from backend.app.config import Settings
from backend.app.schemas.benchmark import Benchmark, Turn
from backend.app.schemas.world import Contract, Text
from .arms import Pacer, evaluate
from .cases import ROOT, load_cases
from .grader import assemble


class Entry(Contract):
    fingerprint: Text
    turn: Turn


def recover(path, fingerprint, mode):
    done = {}
    if not path.exists():
        return done
    with path.open("rb+") as stream:
        while line := stream.readline():
            if not line.endswith(b"\n"):
                # Only the final torn append may be discarded.
                try:
                    Entry.model_validate_json(line)
                except ValidationError:
                    if not line.lstrip().startswith(b"{"):
                        raise
                    stream.seek(-len(line), 1)
                    stream.truncate()
                    break
                stream.write(b"\n")
            entry = Entry.model_validate_json(line)
            turn = entry.turn
            if entry.fingerprint != fingerprint or (turn.execution_mode == "mock") != (mode == "mock"):
                raise ValueError("Checkpoint configuration mismatch. Choose another --output-dir.")
            done[turn.case_id, turn.arm] = turn
    return done


def run_id(cases, settings, mode):
    digest = sha256()
    config = [mode, settings.llm_model, settings.llm_fallback_model, settings.llm_base_url]
    digest.update(json.dumps(config if mode == "live" else [mode]).encode())
    for case in cases:
        digest.update(case.model_dump_json().encode())
        digest.update(case.world.model_dump_json().encode())
    for folder in (ROOT, ROOT.parent / "app" / "agent"):
        for source in sorted(folder.glob("*.py")):
            digest.update(source.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


async def run(args):
    cases = load_cases()
    settings = Settings()
    fingerprint = run_id(cases, settings, args.mode)
    selected = getattr(args, "diagnose_agent", None)
    if selected:
        by_id = {c.case_id: c for c in cases}
        unknown = set(selected) - by_id.keys()
        if unknown:
            raise ValueError(f"Unknown case IDs: {sorted(unknown)}")
        cases = [by_id[key] for key in dict.fromkeys(selected)]
    else:
        cases = cases[:args.limit]
    folder = args.output_dir
    folder.mkdir(parents=True, exist_ok=True)
    checkpoint = folder / f"{args.mode}-{fingerprint[:16]}.jsonl"
    # Diagnostic runs must never repair, append to or reuse a benchmark checkpoint.
    done = {} if selected else recover(checkpoint, fingerprint, args.mode)
    path = folder / ("latest_report.json" if len(cases) == 50 else f"{args.mode}_smoke.json")
    if not selected and args.mode == "mock" and path.exists() and Benchmark.model_validate_json(
            path.read_bytes()).execution_mode != "mock":
        path = folder / "mock_report.json"
    pacer = Pacer(args.delay)
    slots = asyncio.Semaphore(args.concurrency)
    async with AsyncExitStack() as stack:
        client = None
        if args.mode == "live":
            if not settings.api_key:
                raise ValueError("Set LLM_API_KEY in the environment or backend/.env for live runs.")
            http_client = None
            if settings.eval_ipv4_only:
                transport = httpx.AsyncHTTPTransport(local_address="0.0.0.0", retries=2)
                http_client = httpx.AsyncClient(transport=transport)
            client = await stack.enter_async_context(AsyncOpenAI(api_key=settings.api_key,
                base_url=settings.llm_base_url, max_retries=0, http_client=http_client,
                timeout=httpx.Timeout(60., connect=10.)))
        if selected:
            stream = stack.enter_context(NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=folder, prefix=f"diagnostic-{args.mode}-",
                suffix=".jsonl", delete=False))
            print(f"Agent diagnostic log: {stream.name}", flush=True)
            # Keep logging outside the agent's exception handlers so a write
            # error cannot itself cause an offline fallback.
            for case in cases:
                events = []

                def record(event, **fields):
                    events.append({"event": event, **fields})

                try:
                    turn = await evaluate(case, "agent", settings, client, pacer, diagnostic=record)
                    record("result", execution_mode=turn.execution_mode, grounded=turn.grounded,
                           models=turn.models, primary_failure_code=turn.primary_failure_code)
                finally:
                    for event in events:
                        line = json.dumps(dict(case_id=case.case_id, fingerprint=fingerprint, **event))
                        print(line, file=stream)
                        if event["event"] in ("error", "fallback", "result"):
                            print(case.case_id, json.dumps(event), flush=True)
                    stream.flush()
            return
        stream = stack.enter_context(checkpoint.open("ab"))

        async def run_case(case):
            async with slots:
                for arm in ("baseline", "agent"):
                    key = case.case_id, arm
                    if key in done and not (args.retry_fallback and
                                            done[key].execution_mode == "offline_fallback"):
                        continue
                    turn = await evaluate(case, arm, settings, client, pacer)
                    entry = Entry(fingerprint=fingerprint, turn=turn)
                    stream.write(entry.model_dump_json().encode() + b"\n")
                    stream.flush()
                    done[key] = turn
                    print(f"{case.case_id} {arm} {turn.execution_mode}", flush=True)

        tasks = [asyncio.create_task(run_case(case)) for case in cases]
        try:
            await asyncio.gather(*tasks)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
    model = settings.llm_model if client else "mock-always-approve / mock-script"
    result = assemble(cases, done, model, fingerprint)
    payload = result.model_dump_json(indent=2)
    Benchmark.model_validate_json(payload)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(payload, encoding="utf-8")
    tmp.replace(path)
    print(f"{path} execution_mode={result.execution_mode} cases={len(cases)}")
    print(result.report.model_dump_json(exclude={"failures"}, indent=2))
    print(f"guardrails={result.guardrail_count} ({result.guardrail_rate_pct}%) "
          f"grounded={sum(r.agent.turn.grounded for r in result.records)}/{len(cases)} "
          f"spatial={sum(s.passed for s in result.spatial)}/{len(result.spatial)}")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=["live", "mock"])
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--concurrency", type=int, default=1)
    parser.add_argument("--delay", type=float, default=13., help="Seconds between provider requests")
    parser.add_argument("--output-dir", type=Path, default=ROOT)
    parser.add_argument("--retry-fallback", action="store_true", help="Repeat only fallback turns and missing work")
    parser.add_argument("--diagnose-agent", nargs="+", metavar="ID",
                        help="Run only these agent turns serially in a fresh diagnostic log. No report or checkpoint changes.")
    args = parser.parse_args()
    if args.diagnose_agent and (args.limit != 50 or args.retry_fallback or args.concurrency != 1):
        parser.error("--diagnose-agent runs serially and cannot be combined with --limit or --retry-fallback")
    if not 1 <= args.limit <= 50 or args.concurrency < 1 or not isfinite(args.delay) or args.delay < 0:
        parser.error("Use limit 1..50, positive concurrency and a finite nonnegative delay.")
    try:
        asyncio.run(run(args))
    except APITimeoutError as error:
        stage = type(error.__cause__).__name__
        parser.exit(1, f"Provider timeout ({stage}). Completed arms remain checkpointed.\n")
    except (ValueError, OpenAIError, OSError) as error:
        parser.exit(1, f"{type(error).__name__}: {error}\nCompleted arms remain checkpointed.\n")


if __name__ == "__main__":
    main()
