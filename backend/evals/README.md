# Phase 4 scientific grounding benchmark

Run from the repository root in PowerShell. The tracked snapshot is a **mock** run.

```powershell
backend\.venv\Scripts\python.exe -m backend.evals.run_eval --mode mock
backend\.venv\Scripts\python.exe -m backend.evals.run_eval --mode live --limit 2
backend\.venv\Scripts\python.exe -m backend.evals.run_eval --mode live --concurrency 1 --delay 13
```

Live mode uses Phase 3 Settings. Set LLM_API_KEY in backend/.env or the environment.
Set LLM_MODEL and LLM_FALLBACK_MODEL to model IDs available to your Gemini account.
LLM_BASE_URL defaults to the Google OpenAI-compatible endpoint. The same primary
model starts both arms. Each turn records the model IDs used, including Phase 3
secondary model attempts. Mock mode makes no external calls.

## Diagnose individual agent turns

```powershell
backend\.venv\Scripts\python.exe -m backend.evals.run_eval --mode live --diagnose-agent EH10 EH11 EH12 EH14 --delay 15
```

This runs each named agent once, serially, even if it has an existing result.
It skips baselines, checkpoint recovery, grading and report publication. Each
invocation prints the path to a new diagnostic-live-*.jsonl under --output-dir
(default backend/evals). Read the events before each fallback for provider
status, finish reason, requested tools, validated arguments, inventory and
remaining steps. A result with execution_mode live means the failure did not
reproduce. Use --mode mock for a quota-free wiring check. Ordinary benchmark
fingerprints still include the agent and evaluator source.

## Running on a quota

The default global interval is 13 seconds between provider requests, including
follow-ups. A turn can use multiple requests. The shared rate limiter backs off
on 429, 502, 503 and 504 for 1, 2 and 4 seconds or longer for a numeric Retry-After.
The SDK allows 10 seconds to connect and 60 seconds per read. If IPv6 connections
stall, set EVAL_IPV4_ONLY=true in backend/.env to use a direct IPv4 transport
with two connection retries. Leave it unset for environments requiring a proxy.
The normal interactive agent timeout stays at 3.5 seconds.

Each completed arm is flushed to a mode-specific JSONL checkpoint. Repeat the same
command to resume, or increase --limit after a smoke test. Use --retry-fallback
to replay only offline agent turns and missing work. Use a new --output-dir for
a fresh experiment. Keep one process per output directory. Changes to the cases,
worlds, model settings or agent and harness source can start a new checkpoint.
An interrupted arm can incur additional requests. Invalid baseline JSON or an
exhausted baseline provider stops the run without inventing a baseline verdict.
Any offline agent turn marks the whole comparison offline_fallback.

## Reading the result

Full runs atomically publish latest_report.json in the output directory. Smoke
runs write a separate mode-specific file. A mock run preserves an existing live
or fallback snapshot and writes mock_report.json instead. The API reads the
default directory only. GET /api/evals/latest returns the full audit envelope.
GET /api/evals/report returns its strict v1 EvalReport with X-Execution-Mode.
Both return a structured 404 without a complete valid snapshot.

- Live A receives only the world name, prompt and output conventions. Mock A
  always approves. Mock B scripts tool calls using the Phase 3 intent parser
  and optimistic prose. Both B modes run the real Agent and deterministic tools.
- Verdict accuracy counts exact boolean matches. Fatal rate counts false approvals
  over all cases. Cause precision counts correct primary diagnoses over predicted
  failures. The v1 failures list contains baseline verdict mismatches. Records
  retain both arms, tool evidence, final verdicts and classifications.
- Grounding checks ordered tool arguments and physics evidence independently of
  verdict accuracy. Rover errors expose a diagnostic instead of a tool trace.
  Guardrail counts reflect Phase 3 guardrail_applied flags, including routine
  rejections. They do not establish that a model explicitly argued for success.
- Honesty uses a deterministic text heuristic for explicit uncertainty about
  exoplanet conditions. Missing disclosures fail. It cannot verify arbitrary prose.
  The two NASA rows are frozen Phase 2 inputs. Results concern simulator rules.
- Latency includes queueing, retries and tools. P95 uses nearest rank. Token means
  use turns with known usage. Missing usage is null per turn. Empty denominators
  return zero to satisfy the numeric report contract.
- Spatial checks use four shared 128 by 128 maps and one labeled synthetic crater
  on Jezero. They compare balanced site score to the uniform mean over reachable
  pads below 8 degrees and verify the A* path and simplified route. The targets
  are less than 25 degrees and greater than 40 percent improvement.

## Verification commands and raw output

```powershell
backend\.venv\Scripts\pytest.exe -p no:cacheprovider -v | Tee-Object -FilePath backend\evals\pytest-output.txt
backend\.venv\Scripts\python.exe -m backend.evals.run_eval --mode mock | Tee-Object -FilePath backend\evals\mock-output.txt
git diff --check
```

The final unabridged command output is in [pytest-output.txt](pytest-output.txt)
and [mock-output.txt](mock-output.txt). The suite also runs the CLI against a
temporary output directory with --mode mock --concurrency 2, first with --limit 2
and then across all cases after simulating an interrupted checkpoint.
