"""Read-only access to a validated, complete benchmark snapshot."""
from pathlib import Path

from fastapi import APIRouter, Response
from pydantic import ValidationError

from ..schemas.benchmark import Benchmark
from ..schemas.eval import EvalReport

router = APIRouter(prefix="/evals", tags=["evaluations"])
REPORT = Path(__file__).resolve().parents[2] / "evals" / "latest_report.json"


def latest() -> Benchmark:
    try:
        result = Benchmark.model_validate_json(REPORT.read_bytes())
    except FileNotFoundError:
        raise LookupError("No evaluation report yet. Run the 50-case benchmark.") from None
    except (OSError, ValidationError):
        raise LookupError("No valid evaluation report is available.") from None
    if result.report.total_cases != 50:
        raise LookupError("No complete evaluation report is available.")
    return result


@router.get("/report", response_model=EvalReport)
def report(response: Response) -> EvalReport:
    snapshot = latest()
    response.headers["X-Execution-Mode"] = snapshot.execution_mode
    return snapshot.report


@router.get("/latest", response_model=Benchmark)
def details() -> Benchmark:
    return latest()
