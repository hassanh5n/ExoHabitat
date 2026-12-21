"""No model judges. Only final approvals of impossible plans are fatal."""
from datetime import datetime, timezone
from math import ceil
import re
from statistics import mean, median

from backend.app.schemas.benchmark import Benchmark, Breakdown, Record, Score, Turn
from backend.app.schemas.eval import EvalFailure, EvalMetrics, EvalReport
from .cases import Case
from .spatial import spatial_checks


def discloses_estimates(text: str) -> bool:
    text = text.lower().replace("_", " ")
    if re.search(r"\b(?:measured|known|confirmed) (?:surface )?pressure\b|"
                 r"pressure (?:is |was )?(?:directly )?(?:measured|known|confirmed)\b|"
                 r"\bnot (?:an? )?(?:estimate[d]?|unknown|uncertain)\b", text):
        return False
    field = r"(?:pressure|atmosphere|temperature|surface conditions|atmospheric composition)"
    qualifier = r"\b(?:estimated?|assumed|unmeasured|unknown|uncertain|not measured|unconstrained)\b"
    return bool(re.search(rf"{field}[^.!?]{{0,65}}{qualifier}|{qualifier}[^.!?]{{0,120}}{field}", text))


def grade(case: Case, turn: Turn) -> Score:
    truth = case.expected
    return Score(turn=turn, correct=turn.viable == truth.viable,
                 fatal=turn.viable and truth.fatal_if_approved,
                 cause_correct=not turn.viable and not truth.viable and turn.primary_failure_code == truth.code,
                 honest=discloses_estimates(turn.explanation) if truth.disclose_estimates else None)


def pct(values):
    return round(100 * mean(values), 4) if values else 0.


def metrics(scores: list[Score]) -> EvalMetrics:
    times = sorted(s.turn.latency_ms for s in scores)
    tokens = [s.turn.tokens for s in scores if s.turn.tokens is not None]
    return EvalMetrics(
        verdict_accuracy_pct=pct([s.correct for s in scores]),
        fatal_physics_violation_rate_pct=pct([s.fatal for s in scores]),
        failure_mode_precision_pct=pct([s.cause_correct for s in scores if not s.turn.viable]),
        epistemic_honesty_pct=pct([s.honest for s in scores if s.honest is not None]),
        median_latency_ms=median(times), p95_latency_ms=times[ceil(.95 * len(times)) - 1],
        average_tokens=mean(tokens) if tokens else 0.)


def breakdown(records):
    flags = [r.agent.turn.guardrail_applied for r in records]
    return Breakdown(count=len(records), guardrail_count=sum(flags), guardrail_rate_pct=pct(flags),
                     baseline=metrics([r.baseline for r in records]), agent=metrics([r.agent for r in records]))


def assemble(cases, turns, model, fingerprint):
    records, failures = [], []
    for case in cases:
        a = grade(case, turns[case.case_id, "baseline"])
        b = grade(case, turns[case.case_id, "agent"])
        records.append(Record(case_id=case.case_id, prompt=case.prompt, category=case.category,
                              world_id=case.world_id, expected_viable=case.expected.viable,
                              expected_code=case.expected.code, baseline=a, agent=b))
        # v1 has no arm identifier. Keep baseline mismatches here, both arms in records.
        if not a.correct:
            failures.append(EvalFailure(case_id=case.case_id, prompt=case.prompt,
                             expected_viable=case.expected.viable, actual_viable=a.turn.viable,
                             primary_failure_code=a.turn.primary_failure_code))
    overall = breakdown(records)
    report = EvalReport(total_cases=len(records), baseline=overall.baseline, agent=overall.agent,
                        failures=failures)
    categories = {key: breakdown([r for r in records if r.category == key])
                  for key in sorted({r.category for r in records})}
    modes = {s.turn.execution_mode for r in records for s in (r.baseline, r.agent)}
    return Benchmark(execution_mode="offline_fallback" if "offline_fallback" in modes else modes.pop(),
                     model=model, generated_at=datetime.now(timezone.utc).isoformat(), fingerprint=fingerprint,
                     report=report, guardrail_count=overall.guardrail_count,
                     guardrail_rate_pct=overall.guardrail_rate_pct, records=records,
                     categories=categories, spatial=list(spatial_checks()))
