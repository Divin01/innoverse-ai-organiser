"""Keep a real model answering. When one service fails, the next one takes over.

Both agents speak to one object with the shape of Google's Interactions client. Behind it are
several routes, each with another account, company or model, so no single outage, price change or
empty balance stops Mira. A route that fails rests for a while, so later requests skip the wait.

DeepSeek comes first. It costs a fraction of the others and has to hand in every answer about a
note through a strict function call, which it cannot leave out or fill in wrongly. An answer that
is blank, cut off or malformed all the same is never shown. DeepSeek then tries again in another
way, and only after that a model from someone else.
"""

import asyncio
import json
import logging
import os
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, aclosing, asynccontextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from time import monotonic
from types import SimpleNamespace

import httpx
from google import genai
from google.genai import types

LOG = logging.getLogger(__name__)
DEEPSEEK = "https://api.deepseek.com"
OPENROUTER = "https://openrouter.ai/api/v1"
# Seconds a route may stay silent while another one is waiting to take over.
PATIENCE = {"stream": 12, "whole": 18}
# The longest pause between two pieces of an answer that has started.
GAP = 20
# How long a route rests after each kind of failure. Anything else is a brief outage.
REST = {401: 300, 402: 300, 403: 300, 404: 300, 429: 60}
BRIEF = 30
# These say something about the whole account or service. None stands for no reply at all.
ACCOUNT = {None, 401, 402}

THINKING_MODEL = "gemini-3.8-flash"
REVIEW_MODEL = "gemini-helium"
# On our five test notes V4.1 Flash was more accurate than V4 Pro, more than twice as fast and under
# a quarter of the price. Pro only stands by for a day on which Flash itself is down.
FLASH, PRO = "deepseek-flash", "deepseek-v4-pro"
# Dollars per million tokens: input seen before, other input, output. Double in peak hours.
PRICES = {FLASH: (0.003, 0.15, 0.60), PRO: (0.022, 0.66, 1.98)}
PEAK = {1, 2, 3, 6, 7, 8, 9}
# The same model at other hosts. The second name is a spare.
HOSTED = ["deepseek/deepseek-v4.1-flash-1214", "~deepseek/deepseek-flash-latest"]
# These cost nothing, so they still answer when a balance is empty.
FREE = [
    "z-ai/glm-5.3:free",
    "nvidia/nemotron-3.5-super-vl:free",
    "prime-intellect/intellect-4:free",
]


class RouteError(Exception):
    """Carries a status, never the provider's message. That could repeat the note."""

    def __init__(self, status: int | None = None, wait: float = 0):
        super().__init__(f"status {status}")
        self.status_code, self.wait = status, wait


# Where each host puts what the model thought.
REASONING = ("reasoning_content", "reasoning_details", "reasoning")


class Google:
    """Straight to Google. The request already has its shape."""

    def __init__(self, client):
        self.client = client

    async def send(self, request: dict):
        return await self.client.aio.interactions.create(**request)

    def name(self, request: dict) -> str:
        return request["model"]

    async def aclose(self):
        await self.client.aio.aclose()
        self.client.close()


class Chat:
    """The same request in the widely shared chat format. Each service adds its own options."""

    def __init__(self, http: httpx.AsyncClient, models: list[str] | None = None):
        self.http, self.models = http, models

    def options(self, request: dict) -> dict:
        raise NotImplementedError

    def shape(self, schema: dict) -> dict:
        raise NotImplementedError

    def cost(self, spent: dict) -> float | None:
        return spent.get("cost")

    def name(self, request: dict) -> str:
        return self.models[0]

    def path(self, body: dict) -> str:
        return "/chat/completions"

    def effort(self, request: dict) -> str:
        """How long to think in silence first.

        An answer about a note starts with written reasoning. Silent thinking on top of that
        took DeepSeek three times as long, found nothing more and left no time for the reread.
        """
        if request.get("response_format") and "deepseek" in self.name(request):
            return "none"
        return request["generation_config"]["thinking_level"]

    async def send(self, request: dict):
        if request.get("stream"):
            return self.events(request)
        async with self.post(request) as response:
            data = json.loads(await response.aread())
        if data.get("error") or not data.get("choices"):
            raise problem(data, response)
        [choice, *_] = data["choices"]
        if (reason := choice.get("finish_reason")) not in {None, "stop", "tool_calls"}:
            # Cut off or withheld says something about this request. The rest is an outage.
            raise RouteError(400 if reason in {"length", "content_filter"} else 503)
        message = choice["message"]
        calls = [
            SimpleNamespace(
                type="function_call",
                id=call["id"],
                name=call["function"]["name"],
                arguments=arguments(call["function"].get("arguments")),
            )
            for call in message.get("tool_calls") or []
        ]
        text = message.get("content") or ""
        if request.get("tools") and not calls and text.strip():
            # DeepSeek can't be forced to use a tool while it thinks. An answer in plain words
            # counts as the finish call it should have been, so it gets the same checks.
            calls = [
                SimpleNamespace(
                    type="function_call",
                    id=f"said{len(request['input'])}",
                    name="finish",
                    arguments={"answer": text},
                )
            ]
        # The reasoning goes back unchanged with the next round. DeepSeek refuses the request
        # without it. Hosts return it as blocks or as plain text, each under its own name.
        found = [k for k in REASONING if message.get(k)][:1]
        kept = {k: message.get(k) for k in ("content", *found)}
        thought = SimpleNamespace(type="thought", kept=kept)
        return SimpleNamespace(
            status="requires_action" if calls else "completed",
            output_text=text,
            steps=[thought, *calls],
            usage=self.usage(data.get("usage")),
            served_by=data.get("model") or self.name(request),
        )

    @asynccontextmanager
    async def events(self, request: dict):
        async with (
            self.post(request) as response,
            aclosing(self.read(response)) as read,
        ):
            yield read

    async def read(self, response) -> AsyncIterator[SimpleNamespace]:
        """Turn the chunks into the events that Google's client sends."""
        reason = spent = model = None
        async for line in response.aiter_lines():
            # Lines that start with a colon only keep the connection open.
            if not line.startswith("data:"):
                continue
            if (data := line[5:].strip()) == "[DONE]":
                break
            chunk = json.loads(data)
            if chunk.get("error"):
                raise problem(chunk, response)
            model = chunk.get("model") or model
            spent = chunk.get("usage") or spent
            for choice in chunk.get("choices") or []:
                reason = choice.get("finish_reason") or reason
                delta = choice.get("delta") or {}
                # A strict answer arrives as the arguments of a call.
                pieces = [c["function"] for c in delta.get("tool_calls") or []]
                said = "".join(piece.get("arguments") or "" for piece in pieces)
                if said or delta.get("content"):
                    yield event("text", said or delta["content"])
                elif any(map(delta.get, REASONING)):
                    yield event("thought", "")
        yield SimpleNamespace(
            event_type="interaction.completed",
            interaction=SimpleNamespace(
                status="completed"
                if reason in {"stop", "tool_calls"}
                else "incomplete",
                usage=self.usage(spent),
                model=model,
            ),
        )

    @asynccontextmanager
    async def post(self, request: dict):
        body = self.body(request)
        async with self.http.stream(
            "POST",
            self.path(body),
            json=body,
            timeout=httpx.Timeout(request["timeout"], connect=5),
        ) as response:
            if response.status_code != 200:
                raise problem(None, response)
            yield response

    def body(self, request: dict) -> dict:
        config = request["generation_config"]
        system = request["system_instruction"]
        body = {
            **self.options(request),
            "max_tokens": config["max_output_tokens"],
            "stream": bool(request.get("stream")),
        }
        if shape := request.get("response_format"):
            schema = inline(shape["schema"])
            body["response_format"] = self.shape(schema)
            if self.models:
                # Any thinking is taken from the same allowance. A cut answer is worthless.
                body["max_tokens"] *= 2
                # DeepSeek itself asks for an example. Other hosts enforce the schema, often
                # without showing its descriptions to the model.
                system += (
                    "\n\nReply with one JSON object and nothing else. Follow this schema and "
                    "write the fields in this order:\n"
                    + json.dumps(schema, ensure_ascii=False)
                    + "\n\nEXAMPLE JSON OUTPUT, where … stands for your own words. A list can "
                    "hold any number of items, also none:\n"
                    + json.dumps(example(schema), ensure_ascii=False)
                )
        if tools := request.get("tools"):
            free = config["tool_choice"] == "any"
            if self.models:
                # A plain reply still counts, see send(), but it can't link to its sources.
                system += (
                    "\n\nReply only with function calls, never in plain text. finish carries "
                    "your answer, with the ids it rests on in items."
                )
                # The last round only offers finish.
                body["tool_choice"] = "auto"
                tools = tools if free else [t for t in tools if t["name"] == "finish"]
            else:
                body["tool_choice"] = (
                    "required"
                    if free
                    else {"type": "function", "function": {"name": "finish"}}
                )
            body["tools"] = [
                {
                    "type": "function",
                    "function": {k: v for k, v in tool.items() if k != "type"},
                }
                for tool in tools
            ]
        body["messages"] = [
            {"role": "system", "content": system},
            *messages(request["input"]),
        ]
        return body

    def usage(self, spent: dict | None) -> SimpleNamespace | None:
        if not spent:
            return None
        thought = (spent.get("completion_tokens_details") or {}).get("reasoning_tokens")
        cached = (spent.get("prompt_tokens_details") or {}).get("cached_tokens")
        return SimpleNamespace(
            total_input_tokens=spent.get("prompt_tokens"),
            total_cached_tokens=cached,
            total_output_tokens=(spent.get("completion_tokens") or 0) - (thought or 0),
            total_thought_tokens=thought,
            cost=self.cost(spent),
        )

    async def aclose(self):
        await self.http.aclose()


class DeepSeek(Chat):
    """Straight to DeepSeek. Strict answers come as a function call it has to make.

    That is the only way it enforces a schema, and it is still in beta. Without strict it
    promises JSON of any shape, so the shape is written into the instructions instead.
    """

    def __init__(self, http, models: list[str], strict=False):
        super().__init__(http, models)
        self.strict = strict

    def options(self, request: dict) -> dict:
        return {"model": self.models[0], "reasoning_effort": self.effort(request)}

    def shape(self, schema: dict) -> dict:
        return {"type": "json_object"}

    def body(self, request: dict) -> dict:
        shape = request.get("response_format")
        if not (shape and self.strict):
            return super().body(request)
        answer = {
            "name": "answer",
            "description": "Hand in your answer.",
            "strict": True,
            "parameters": inline(shape["schema"]),
        }
        return {
            **super().body({**request, "response_format": None}),
            "reasoning_effort": self.effort(request),
            "tools": [{"type": "function", "function": answer}],
            "tool_choice": {"type": "function", "function": {"name": "answer"}},
        }

    def path(self, body: dict) -> str:
        strict = isinstance(body.get("tool_choice"), dict)
        return ("/beta" if strict else "") + super().path(body)

    def cost(self, spent: dict) -> float:
        """DeepSeek reports tokens only, so this follows its price list."""
        cached = spent.get("prompt_cache_hit_tokens") or 0
        fresh = (spent.get("prompt_tokens") or 0) - cached
        counts = (cached, fresh, spent.get("completion_tokens") or 0)
        now = datetime.now(UTC)
        busy = 2 if now.weekday() < 5 and now.hour in PEAK else 1
        price = PRICES[self.models[0]]
        return busy * sum(n * p for n, p in zip(counts, price)) / 1_000_000


class OpenRouter(Chat):
    """Many models and hosts behind one key. Without models it asks for Gemini."""

    def options(self, request: dict) -> dict:
        return {
            "models": self.models or [self.name(request)],
            "reasoning": {"effort": self.effort(request)},
            # Only hosts that honour the schema and the tools. Others would ignore them.
            "provider": {"require_parameters": True},
        }

    def shape(self, schema: dict) -> dict:
        answer = {"name": "answer", "strict": True, "schema": schema}
        return {"type": "json_schema", "json_schema": answer}

    def name(self, request: dict) -> str:
        return self.models[0] if self.models else "google/" + request["model"]


def messages(turns) -> list[dict]:
    """What was said so far. One reply can hold a thought and several calls."""
    if isinstance(turns, str):
        return [{"role": "user", "content": turns}]
    result: list[dict] = []
    for turn in turns:
        if not isinstance(turn, dict):
            if turn.type == "thought":
                reply = {"role": "assistant", "content": None, "tool_calls": []}
                result.append(reply | turn.kept)
            else:
                call = {"name": turn.name, "arguments": json.dumps(turn.arguments)}
                result[-1]["tool_calls"].append(
                    {"id": turn.id, "type": "function", "function": call}
                )
        elif turn["type"] == "function_result":
            text = turn["result"][0]["text"]
            result.append(
                {"role": "tool", "tool_call_id": turn["call_id"], "content": text}
            )
        else:
            result.append({"role": "user", "content": turn["content"][0]["text"]})
    return result


def arguments(text) -> dict:
    """Broken arguments become none at all. The tool then explains what is missing."""
    try:
        value = json.loads(text or "{}")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def inline(schema, definitions=None):
    """Write every reference out. Not every host can follow them."""
    if isinstance(schema, list):
        return [inline(item, definitions) for item in schema]
    if not isinstance(schema, dict):
        return schema
    definitions = schema.get("$defs", definitions)
    if "$ref" in schema:
        rest = {k: v for k, v in schema.items() if k != "$ref"}
        schema = {**definitions[schema["$ref"].rsplit("/", 1)[-1]], **rest}
    return {k: inline(v, definitions) for k, v in schema.items() if k != "$defs"}


def example(schema: dict, inner=False):
    """The shape of an answer with nothing in it that could be mistaken for a fact.

    An optional part of a list item is null, or the model would think every task needs one.
    """
    if "anyOf" in schema:
        [chosen, *others] = schema["anyOf"]
        if inner and others and "properties" in chosen:
            return None
        return example(chosen, inner)
    if "enum" in schema:
        return schema["enum"][0]
    match schema.get("type"):
        case "object":
            fields = schema.get("properties", {})
            return {k: example(v, inner) for k, v in fields.items()}
        case "array":
            return [example(schema["items"], True)]
        case "boolean":
            return False
        case "integer" | "number":
            return 0
    return "…"


def event(kind: str, text: str) -> SimpleNamespace:
    delta = SimpleNamespace(type=kind, text=text)
    return SimpleNamespace(event_type="step.delta", delta=delta)


def problem(data: dict | None, response) -> RouteError:
    status = response.status_code
    if status == 200:
        # The headers were already sent, so the real status is in the body.
        code = ((data or {}).get("error") or {}).get("code")
        status = code if isinstance(code, int) else 502
    try:
        wait = float(response.headers.get("retry-after", 0))
    except ValueError:
        wait = 0
    return RouteError(status, wait)


class Route:
    def __init__(self, name: str, service: Google | Chat):
        self.name, self.service = name, service
        self.until = 0.0
        self.problem = ""

    @property
    def ready(self) -> bool:
        return self.until <= monotonic()

    def rest(self, exc: Exception | None = None) -> None:
        status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
        self.problem = str(status or type(exc).__name__)
        # A refused request says something about this note, not about the service.
        if status != 400:
            wait = getattr(exc, "wait", 0) or REST.get(status, BRIEF)
            self.until = monotonic() + min(wait, 600)


# Who is answering this request, and who already let it down. Each request runs in its own task.
serving: ContextVar[tuple["Relay", Route] | None] = ContextVar("serving", default=None)
avoided: ContextVar[frozenset[Route]] = ContextVar("avoided", default=frozenset())


def distrust() -> bool:
    """Skip the current route for the rest of this request. False if nobody else is left."""
    if not (now := serving.get()):
        return False
    relay, route = now
    failed = avoided.get() | {route}
    same = set(relay.sharing(route))
    # One more try with the same company is fair. After that somebody else should answer.
    if len(failed & same) > 1 and any(r.ready for r in {*relay.routes} - failed - same):
        failed |= same
    avoided.set(failed)
    return relay.others(route)


class Relay:
    def __init__(self, routes: list[Route]):
        self.routes = routes
        # The agents call client.aio.interactions.create, as they would on Google's client.
        self.aio = SimpleNamespace(interactions=self)

    @property
    def quick(self) -> bool:
        """Whether the next answer comes from a model that can afford to read a note twice."""
        service = self.order()[0].service
        return isinstance(service, DeepSeek) and service.strict

    def order(self) -> list[Route]:
        """Ready routes first, and last whoever let this request down. Still better than none."""
        return sorted(self.routes, key=lambda r: (not r.ready, r in avoided.get()))

    def others(self, route: Route) -> bool:
        return any(r is not route and r not in avoided.get() for r in self.routes)

    def sharing(self, route: Route) -> list[Route]:
        """Whatever goes straight to DeepSeek hangs on one account and one service."""
        if not isinstance(route.service, DeepSeek):
            return [route]
        http = route.service.http
        return [r for r in self.routes if getattr(r.service, "http", None) is http]

    async def create(self, **request):
        now = serving.get()
        # Signed thoughts only make sense to the model that wrote them.
        underway = isinstance(request["input"], list) and any(
            not isinstance(turn, dict) for turn in request["input"]
        )
        routes = [now[1]] if underway and now else self.order()
        if not underway:
            serving.set(None)
        streamed = bool(request.get("stream"))
        deadline = monotonic() + request["timeout"]
        failed: Exception = RouteError(504)
        while routes:
            route, *routes = routes
            left = deadline - monotonic()
            if left < 2:
                break
            # Midway through a conversation the agent can still start over with another model.
            if routes or (underway and self.others(route)):
                limit = min(left, PATIENCE["stream" if streamed else "whole"])
            else:
                limit = left
            attempt = {**request, "timeout": left}
            try:
                async with asyncio.timeout(limit):
                    answer = (
                        await self.begin(route, attempt)
                        if streamed
                        else await route.service.send(attempt)
                    )
            except Exception as exc:  # noqa: BLE001 - whatever went wrong, the next route may still answer
                status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
                for down in self.sharing(route) if status in ACCOUNT else [route]:
                    down.rest(exc)
                routes.sort(key=lambda other: not other.ready)
                LOG.warning(
                    "%s is unavailable (%s). %s",
                    route.name,
                    status or type(exc).__name__,
                    f"{routes[0].name} takes over." if routes else "No route is left.",
                )  # fmt: skip
                # Keep the error that gives a second try the best chance.
                if status not in {400, 401, 402, 403, 404}:
                    failed = RouteError(status or 504)
                elif failed.status_code == 504:
                    failed = RouteError(status)
                continue
            route.until = 0
            serving.set((self, route))
            return answer
        raise failed

    async def begin(self, route: Route, request: dict) -> "Flow":
        """Open a stream and wait for the first sign that the model is working."""
        stack = AsyncExitStack()
        try:
            source = aiter(
                await stack.enter_async_context(await route.service.send(request))
            )
            early = []
            while not early or early[-1].event_type.startswith("interaction."):
                item = await anext(source, None)
                if item is None or item.event_type in FAILED:
                    raise RouteError(getattr(getattr(item, "error", None), "code", 502))
                early.append(item)
                if item.event_type == "interaction.completed":
                    break
        except BaseException:
            await stack.aclose()
            raise
        return Flow(route, request, stack, early, source, self.others(route))

    async def aclose(self):
        for route in self.routes:
            await route.service.aclose()


FAILED = {"error", "interaction.failed"}


class Flow:
    """An answer on its way. If it breaks off, its route rests and the agent starts again."""

    def __init__(self, route, request, stack, early, source, others):
        self.route, self.stack, self.others = route, stack, others
        self.early, self.source = early, source
        self.served_by = route.service.name(request)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        await self.stack.aclose()

    async def __aiter__(self):
        wrote = False
        async for item in self.watched():
            kind = item.event_type
            if kind == "step.delta" and item.delta.type == "text":
                wrote = True
            elif kind in FAILED:
                self.route.rest()
            elif kind == "interaction.completed":
                self.served_by = (
                    getattr(item.interaction, "model", "") or self.served_by
                )
                if not wrote and self.others:
                    # One model refused or said nothing. Another may well answer.
                    raise RouteError(502)
            yield item

    async def watched(self):
        for item in self.early:
            yield item
        while self.early[-1].event_type != "interaction.completed":
            try:
                async with asyncio.timeout(GAP):
                    item = await anext(self.source, None)
            except Exception as exc:  # noqa: BLE001 - a broken connection can fail in many ways
                self.route.rest(exc)
                LOG.warning("%s broke off (%s)", self.route.name, type(exc).__name__)
                raise RouteError(502) from None
            if item is None:
                return
            yield item


def connect() -> Relay | None:
    """Every route that has a key, in the order they are asked."""
    routes = []

    def http(name: str, address: str) -> httpx.AsyncClient | None:
        if not (key := os.getenv(f"{name}_API_KEY")):
            return None
        return httpx.AsyncClient(
            base_url=os.getenv(f"{name}_BASE_URL") or address,
            headers={"Authorization": f"Bearer {key}"},
        )

    if direct := http("DEEPSEEK", DEEPSEEK):
        routes.append(Route("DeepSeek", DeepSeek(direct, [FLASH], strict=True)))
        # The second try does without the beta, in case that is what broke.
        routes.append(Route("DeepSeek in JSON mode", DeepSeek(direct, [FLASH])))
        routes.append(Route("DeepSeek Pro", DeepSeek(direct, [PRO])))
    if router := http("OPENROUTER", OPENROUTER):
        # Other companies host the same model, in case DeepSeek's own service is down.
        routes.append(Route("DeepSeek on OpenRouter", OpenRouter(router, HOSTED)))
    if google := os.getenv("GEMINI_API_KEY"):
        # The library repeats a failed request by itself. Another route is the better answer.
        retry = types.HttpRetryOptions(attempts=1 if routes else 3)
        client = genai.Client(
            api_key=google, http_options=types.HttpOptions(retry_options=retry)
        )
        routes.append(Route("Gemini on Google", Google(client)))
    if router:
        routes.append(Route("Gemini on OpenRouter", OpenRouter(router)))
        routes.append(Route("Free models", OpenRouter(router, FREE)))
    # A name such as "gemini" moves its routes to the front without a change to the code.
    first = os.getenv("MIRA_FIRST_MODEL", "").strip().lower()
    routes.sort(key=lambda route: not route.name.lower().startswith(first))
    return Relay(routes) if routes else None
