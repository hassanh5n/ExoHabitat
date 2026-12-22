"""Bounded OpenAI-compatible tool loop. A provider outage never replays a mutation."""
import asyncio
from collections.abc import Callable
import random
import re

import httpx
from openai import APIStatusError, AsyncOpenAI, OpenAIError
from pydantic import ValidationError

from ..config import Settings
from ..schemas.mission import ActionRequest, AgentResponse, CropOutcome, MissionState, StructureOutcome
from ..schemas.world import WorldConfig
from .fallback_narrator import check_target, offline_plan, render
from .prompts import SYSTEM_PROMPT
from .tools import DEFINITIONS, TOOLS, Context, Deployment, MissionTools, Planting, RoverError, Scouting, failed


def checked_args(name: str, arguments: str, pending: list[tuple[str, Context]],
                 bound: bool, prompt: str, diagnostic: Callable[..., None] | None = None) -> Context:
    """Bind explicit player actions while allowing additional read-only lookups."""
    schema, _ = TOOLS[name]
    args = schema.model_validate_json(arguments)
    if diagnostic:
        diagnostic("arguments", supplied=args.model_dump(exclude_none=True))
    if not isinstance(args, (Deployment, Planting, Scouting)):
        return args
    if not bound:
        if isinstance(args, (Deployment, Planting)) and (
            re.search(r"\b(don't|do not|never)\b", prompt, re.I)
            or not re.search(r"\b(assemble|build|put|install|construct|deploy|plant|grow|sow|set up)\b",
                             prompt, re.I)
        ):
            raise ValueError("Unrequested mission change")
        return args
    if not pending or pending[0][0] != name:
        raise ValueError("Unexpected action")
    expected = pending[0][1]
    if isinstance(args, Deployment):
        if args.item_id != expected.item_id:
            raise ValueError("Unexpected structure")
        if expected.position:
            args = args.model_copy(update={"position": expected.position})
    if isinstance(args, Planting):
        if args.crop_id != expected.crop_id:
            raise ValueError("Unexpected crop")
        if expected.growing_method:
            args = args.model_copy(update={"growing_method": expected.growing_method})
    return args


def _error_details(error: Exception, stage: str) -> dict:
    """No raw provider messages, response bodies, headers or validation inputs."""
    details = {"exception": type(error).__name__}
    if error.__cause__:
        details["cause"] = type(error.__cause__).__name__
    if isinstance(error, APIStatusError):
        details["status"] = error.status_code
        details["code"] = error.code
        details["param"] = error.param
    elif isinstance(error, ValidationError):
        details["validation"] = [{"field": e["loc"], "type": e["type"]}
                                 for e in error.errors(include_input=False)]
    elif stage in ("validate", "execute") and type(error) is ValueError:
        details["detail"] = str(error)
    return details


class Agent:
    def __init__(self, settings: Settings, client: AsyncOpenAI | None, *,
                 completion_timeout_s: float | None = 3.5,
                 diagnostic: Callable[..., None] | None = None):
        self.diagnostic = diagnostic
        self.completion_timeout_s = completion_timeout_s
        self.settings = settings
        self.client = client

    async def _completion(self, model: str, messages: list[dict]):
        async with asyncio.timeout(self.completion_timeout_s):
            response = await self.client.chat.completions.create(
                model=model, messages=messages, tools=DEFINITIONS, temperature=0.1,
                tool_choice="auto")
        choice = response.choices[0]
        if self.diagnostic:
            self.diagnostic("completion", model=model, finish_reason=getattr(choice, "finish_reason", None),
                            refusal=bool(getattr(choice.message, "refusal", None)),
                            has_text=bool(getattr(choice.message, "content", None)))
        return choice.message

    async def run(self, world: WorldConfig, state: MissionState,
                  request: ActionRequest, *, cached_plan: list | None = None) -> AgentResponse:
        tools = MissionTools(world, state)
        check_target(request.prompt or "", world.world_id)
        if cached_plan:
            for name, arguments in cached_plan:
                await tools.execute(name, TOOLS[name][0].model_validate(arguments))
            return render(tools, fallback=False)
        pending = offline_plan(request)
        prompt = request.prompt or ""
        # Explicit menu actions bypass the provider. A known target/method is
        # binding even when a model substitutes a different, easier action.
        use_model = self.client is not None and not request.item_id and bool(prompt)
        context = state.model_dump_json(exclude={"session_id"})
        messages = [{"role": "system", "content": SYSTEM_PROMPT + "\nActive mission: " + context},
                    {"role": "user", "content": prompt}]
        model = self.settings.llm_model
        retried = False
        bound = any(isinstance(args, (Deployment, Planting, Scouting)) for _, args in pending)
        failure = False
        log = self.diagnostic
        reason = "round_limit" if use_model else "provider_bypassed"
        for index in range(4 if use_model else 0):
            stage = "provider"
            if log:
                log("round", round=index + 1, model=model, pending=[(n, a.model_dump(exclude_none=True))
                                                                      for n, a in pending])
            try:
                try:
                    message = await self._completion(model, messages)
                except APIStatusError as error:
                    if retried or error.status_code not in (404, 429, 503):
                        raise
                    retried = True
                    if log:
                        log("provider_retry", model=model, **_error_details(error, stage))
                    if error.status_code == 429:
                        await asyncio.sleep(1.5 + random.uniform(0, .25))
                    model = self.settings.llm_fallback_model
                    message = await self._completion(model, messages)
                stage = "response"
                calls = message.tool_calls or []
                if log:
                    log("response", call_count=len(calls))
                if not calls or failure:
                    if tools.trace and (failure or not bound or not pending):
                        return render(tools, fallback=False)
                    reason = "no_tool_calls" if not tools.trace else "incomplete_plan"
                    break
                if len(calls) > 8:
                    reason = "tool_call_limit"
                    break
                messages.append(message.model_dump(exclude_none=True))
                for call in calls:
                    stage = "validate"
                    name = call.function.name
                    if log:
                        log("tool", name=name)
                    args = checked_args(name, call.function.arguments, pending, bound, prompt, log)
                    stage = "execute"
                    if log:
                        log("validated", arguments=args.model_dump(exclude_none=True),
                            inventory=tools.state.structures)
                    trace = await tools.execute(name, args)
                    stage = "tool_result"
                    if pending and pending[0][0] == name:
                        pending.pop(0)
                    messages.append({"role": "tool", "tool_call_id": call.id,
                                     "content": trace.result.model_dump_json()})
                    if isinstance(trace.result, (StructureOutcome, CropOutcome)) and failed(trace.result):
                        failure = True
                        if call != calls[-1]:
                            return render(tools, fallback=False)
                        break
            except (OpenAIError, httpx.HTTPError, OSError, TimeoutError, ValueError,
                    AttributeError, IndexError, KeyError, TypeError) as error:
                reason = stage + "_error"
                if log:
                    log("error", stage=stage, model=model, **_error_details(error, stage))
                break
        else:
            if tools.trace and (failure or not pending):
                return render(tools, fallback=False)

        if log:
            log("fallback", reason=reason, completed=[c.name for c in tools.trace],
                remaining=[(n, a.model_dump(exclude_none=True)) for n, a in pending],
                failed_outcome=failure)
        if not failure and (bound or not tools.trace):
            for name, args in pending:
                try:
                    trace = await tools.execute(name, args)
                except RoverError as error:
                    error.offline_fallback = True
                    raise
                if isinstance(trace.result, (StructureOutcome, CropOutcome)) and failed(trace.result):
                    break
        return render(tools, fallback=True)
