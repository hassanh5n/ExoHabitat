"""Report contracts only. Accuracy and violation rates are percentages."""
from pydantic import Field

from .world import Contract, NonNegative, Percent, Text


class EvalMetrics(Contract):
    verdict_accuracy_pct: Percent
    fatal_physics_violation_rate_pct: Percent
    failure_mode_precision_pct: Percent
    epistemic_honesty_pct: Percent
    median_latency_ms: NonNegative
    p95_latency_ms: NonNegative
    average_tokens: NonNegative


class EvalFailure(Contract):
    case_id: Text
    prompt: Text
    expected_viable: bool
    actual_viable: bool
    primary_failure_code: Text | None


class EvalReport(Contract):
    total_cases: int = Field(gt=0)
    baseline: EvalMetrics
    agent: EvalMetrics
    failures: list[EvalFailure]
