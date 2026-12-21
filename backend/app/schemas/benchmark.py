"""Audit envelope. The v1 EvalReport inside it remains independently consumable."""
from typing import Literal

from pydantic import Field, model_validator

from .eval import EvalMetrics, EvalReport
from .world import Contract, NonNegative, Percent, Text

Mode = Literal["mock", "live", "offline_fallback"]
Arm = Literal["baseline", "agent"]


class Turn(Contract):
    case_id: Text
    arm: Arm
    execution_mode: Mode
    models: list[Text]
    viable: bool
    primary_failure_code: Text | None
    explanation: Text
    solar_kw_est: NonNegative | None = None
    tools: list[Text] = []
    evidence: list[Text] = []
    grounded: bool = False
    guardrail_applied: bool = False
    latency_ms: NonNegative
    tokens: int | None = Field(ge=0)


class Score(Contract):
    turn: Turn
    correct: bool
    fatal: bool
    cause_correct: bool
    honest: bool | None


class Record(Contract):
    case_id: Text
    category: Text
    world_id: Text
    prompt: Text
    expected_viable: bool
    expected_code: Text | None
    baseline: Score
    agent: Score


class Breakdown(Contract):
    count: int = Field(gt=0)
    baseline: EvalMetrics
    agent: EvalMetrics
    guardrail_count: int = Field(ge=0)
    guardrail_rate_pct: Percent


class SpatialResult(Contract):
    terrain: Text
    resolution: int = Field(gt=0)
    compute_ms: NonNegative
    max_slope_deg: NonNegative
    max_grade_deg: NonNegative
    route_clear: bool
    site_score: NonNegative
    random_mean: NonNegative
    gain_pct: float
    passed: bool


class Benchmark(Contract):
    execution_mode: Mode
    model: Text
    generated_at: Text
    fingerprint: Text
    report: EvalReport
    guardrail_count: int = Field(ge=0)
    guardrail_rate_pct: Percent
    categories: dict[Text, Breakdown]
    records: list[Record]
    spatial: list[SpatialResult]

    @model_validator(mode="after")
    def consistent(self):
        if len({r.case_id for r in self.records}) != len(self.records) or len(self.records) != self.report.total_cases:
            raise ValueError("Report size mismatch")
        modes = set()
        for record in self.records:
            for arm in ("baseline", "agent"):
                turn = getattr(record, arm).turn
                if turn.arm != arm or turn.case_id != record.case_id:
                    raise ValueError("Mismatched turn")
                modes.add(turn.execution_mode)
        if self.execution_mode == "offline_fallback":
            if "offline_fallback" not in modes or "mock" in modes:
                raise ValueError("Fallback provenance mismatch")
        elif modes != {self.execution_mode}:
            raise ValueError("Mixed execution modes")
        return self
