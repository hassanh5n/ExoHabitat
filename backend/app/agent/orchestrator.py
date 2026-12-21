"""Bounded OpenAI-compatible tool loop. A provider outage never replays a mutation."""
import asyncio
import random
import re

import httpx
from openai import APIStatusError, AsyncOpenAI, OpenAIError

from ..config import Settings
from ..schemas.mission import ActionRequest, AgentResponse, CropOutcome, MissionState, StructureOutcome
from ..schemas.world import WorldConfig
from .fallback_narrator import check_target, offline_plan, render
from .prompts import SYSTEM_PROMPT
from .tools import DEFINITIONS, TOOLS, Context, Deployment, MissionTools, Planting, RoverError, Scouting, failed


def checked_args(name: str, arguments: str, pending: list[tuple[str, Context]],
                 bound: bool, prompt: str) -> Context:
    """Bind explicit player actions while allowing additional read-only lookups."""
    schema, _ = TOOLS[name]
    args = schema.model_validate_json(arguments)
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


class Agent:
    def __init__(self, settings: Settings, client: AsyncOpenAI | None, *,
                 completion_timeout_s: float | None = 3.5):
        self.completion_timeout_s = completion_timeout_s
        self.settings = settings
        self.client = client

    async def _completion(self, model: str, messages: list[dict]):
        async with asyncio.timeout(self.completion_timeout_s):
            response = await self.client.chat.completions.create(
                model=model, messages=messages, tools=DEFINITIONS, temperature=0.1,
                tool_choice="auto")
        return response.choices[0].message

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
        for _ in range(4 if use_model else 0):
            try:
                try:
                    message = await self._completion(model, messages)
                except APIStatusError as error:
                    if retried or error.status_code not in (404, 429, 503):
                        raise
                    retried = True
                    if error.status_code == 429:
                        await asyncio.sleep(1.5 + random.uniform(0, .25))
                    model = self.settings.llm_fallback_model
                    message = await self._completion(model, messages)
                calls = message.tool_calls or []
                if not calls or failure:
                    if tools.trace and (failure or not bound or not pending):
                        return render(tools, fallback=False)
                    break
                if len(calls) > 8:
                    break
                messages.append(message.model_dump(exclude_none=True))
                for call in calls:
                    name = call.function.name
                    args = checked_args(name, call.function.arguments, pending, bound, prompt)
                    trace = await tools.execute(name, args)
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
                    AttributeError, IndexError, KeyError, TypeError):
                break
        else:
            if tools.trace and (failure or not pending):
                return render(tools, fallback=False)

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
