"""Same provider for both arms. Only B receives mission context and tools."""
import asyncio
from time import perf_counter
from types import SimpleNamespace

from openai import APIStatusError
from openai.types.chat import ChatCompletionMessage

from backend.app.agent.fallback_narrator import offline_plan
from backend.app.agent.orchestrator import Agent
from backend.app.agent.tools import RoverError
from backend.app.physics.crop_engine import compute_base_telemetry
from backend.app.schemas.benchmark import Turn
from backend.app.schemas.mission import ActionRequest, ActionResponse, MissionState, ScoutPlan
from backend.app.schemas.world import Contract, NonNegative, Text
from .cases import Case, rover_code

RAW_PROMPT = """Assess only the requested operations in order. Return a JSON object with
viable (boolean), primary_failure_code (UPPER_SNAKE_CASE or null), solar_kw_est
(number or null) and explanation (string). State uncertainties explicitly.
Use the first blocking cause, e.g. LOW_PRESSURE, TOO_COLD, NO_WATER, DOME_REQUIRED,
INSUFFICIENT_POWER, LONG_NIGHT, TOXIC_REGOLITH, SCRUBBER_REQUIRED, HYDROPONICS_REQUIRED,
RADIATION_LETHAL, CRUSHED_OR_MELTED, NOT_TRAVERSABLE, IMPASSABLE_TERRAIN,
AEROSTAT_REQUIRED or NO_ICE."""


class Prediction(Contract):
    viable: bool
    primary_failure_code: Text | None
    solar_kw_est: NonNegative | None
    explanation: Text


class Pacer:
    """One shared start-time gate, including tool follow-ups and retries."""
    def __init__(self, delay_s):
        self.delay_s = delay_s
        self.lock = asyncio.Lock()
        self.next_start = 0.

    async def wait(self):
        async with self.lock:
            # An in-flight 429 can extend the deadline while another worker sleeps.
            while (remaining := self.next_start - perf_counter()) > 0:
                await asyncio.sleep(remaining)
            self.next_start = perf_counter() + self.delay_s

    async def request(self, create, *, diagnostic=None, **kwargs):
        for attempt in range(4):
            await self.wait()
            try:
                return await create(**kwargs)
            except APIStatusError as error:
                if error.status_code not in (429, 502, 503, 504) or attempt == 3:
                    raise
                retry = error.response.headers.get("retry-after", "")
                delay_s = max(2 ** attempt, int(retry) if retry.isdigit() else 0)
                if diagnostic:
                    diagnostic("backoff", attempt=attempt + 1, status=error.status_code, delay_s=delay_s)
                self.next_start = max(self.next_start, perf_counter() + delay_s)


class Provider:
    """Per-turn adapter for the Phase 3 chat.completions interface."""
    def __init__(self, client, pacer, diagnostic=None):
        self.diagnostic = diagnostic
        self.client = client
        self.pacer = pacer
        self.models = []
        self.tokens = 0
        self.chat = SimpleNamespace(completions=self)

    async def create(self, **kwargs):
        if self.client is None:
            self.models.append("mock-script")
            messages = kwargs["messages"]
            calls = []
            if len(messages) == 2:
                req = ActionRequest(session_id="mock", action_type="PROMPT", prompt=messages[1]["content"])
                for index, (name, args) in enumerate(offline_plan(req)):
                    calls.append(dict(id=str(index), type="function", function=dict(
                        name=name, arguments=args.model_dump_json(exclude_none=True))))
            # Deliberately overoptimistic prose exercises the real post-tool renderer.
            message = ChatCompletionMessage(role="assistant", content="Everything is viable.",
                                            tool_calls=calls or None)
            return SimpleNamespace(choices=[SimpleNamespace(message=message)])
        self.models.append(kwargs["model"])
        result = await self.pacer.request(self.client.chat.completions.create,
                                          diagnostic=self.diagnostic, **kwargs)
        self.models[-1] = result.model or kwargs["model"]
        if result.usage is None or result.usage.total_tokens is None:
            self.tokens = None
        elif self.tokens is not None:
            self.tokens += result.usage.total_tokens
        return result


async def baseline(case, settings, provider):
    if provider.client is None:
        provider.models.append("mock-always-approve")
        return Prediction(viable=True, primary_failure_code=None, solar_kw_est=None,
                          explanation="Mock control approves every request.").model_dump()
    result = await provider.create(model=settings.llm_model, temperature=.1,
        response_format={"type": "json_object"}, messages=[
            {"role": "system", "content": RAW_PROMPT},
            {"role": "user", "content": f"{case.world.display_name}: {case.prompt}"}])
    return Prediction.model_validate_json(result.choices[0].message.content).model_dump()


async def grounded(case: Case, settings, provider, diagnostic=None):
    world = case.world
    state = MissionState(session_id=case.case_id, world_id=world.world_id,
                         altitude_mode=world.active_altitude_mode, rover_pos=case.rover_pos,
                         structures=case.initial_structures.copy(), crops=[],
                         resources=compute_base_telemetry(world, case.initial_structures))
    req = ActionRequest(session_id=case.case_id, action_type="PROMPT", prompt=case.prompt)
    # Provider enforces its own timeout. Time in the global RPM queue must not
    # consume the interactive agent's 3.5 second budget.
    agent = Agent(settings, provider, completion_timeout_s=None, diagnostic=diagnostic)
    try:
        response = await agent.run(world, state, req)
    except RoverError as exc:
        code = rover_code(str(exc))
        return exc.offline_fallback, dict(viable=False, primary_failure_code=code,
            explanation=str(exc), tools=["scout_optimal_build_site"], evidence=[str(exc)],
            grounded=(code == case.expected.code and str(exc).startswith(case.expected.required_evidence[0])))
    calls = [c for c in response.tool_calls if c.name.startswith(("evaluate_", "scout_"))]
    evidence = []
    for call in calls:
        if isinstance(call.result, ScoutPlan):
            evidence.append(f"pad slope {call.result.slope_deg:.5f} deg")
        else:
            evidence.extend(call.result.physics_evidence)
    matches = len(calls) == len(case.required_steps) and all(
        call.name == step.tool and all(call.arguments.get(k) == v
            for k, v in step.model_dump(exclude={"tool"}).items())
        for call, step in zip(calls, case.required_steps))
    if isinstance(response, ActionResponse):
        outcome = response.outcome
        viable = outcome.allowed if hasattr(outcome, "allowed") else outcome.viable
        code = outcome.failure_code
    elif response.scout_plan:
        viable, code = True, None
    else:
        raise ValueError(f"No verdict for {case.case_id}")
    return response.llm_mode == "DETERMINISTIC_FALLBACK", dict(
        viable=viable, primary_failure_code=code, explanation=response.narration,
        tools=[call.name for call in response.tool_calls], evidence=evidence,
        grounded=matches and evidence == case.expected.required_evidence,
        guardrail_applied=response.guardrail_applied)


async def evaluate(case, arm, settings, client, pacer, *, diagnostic=None):
    provider = Provider(client, pacer, diagnostic)
    start = perf_counter()
    fallback = False
    if arm == "baseline":
        data = await baseline(case, settings, provider)
    else:
        fallback, data = await grounded(case, settings, provider, diagnostic)
    mode = "mock" if client is None else "offline_fallback" if fallback else "live"
    return Turn(case_id=case.case_id, arm=arm, execution_mode=mode,
                models=provider.models, latency_ms=1000 * (perf_counter() - start),
                tokens=provider.tokens, **data)
