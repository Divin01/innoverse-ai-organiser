"""Route model requests across several providers with automatic failover.

Both agents use one client with the interface of Google's Interactions API. Behind it, an ordered
list of routes connects to different providers and models. A route that fails is paused for a
short time, so later requests skip it.

DeepSeek is the primary provider. It returns answers about a note through a strict function call,
which enforces the schema. Blank, truncated or malformed answers are discarded. The request is then
repeated in DeepSeek's JSON mode and after that by a model from another provider.
"""

import asyncio
import json
import logging
import os
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, aclosing, asynccontextmanager
from contextvars import ContextVar
from time import monotonic
from types import SimpleNamespace

import httpx
from google import genai
from google.genai import types

LOG = logging.getLogger(__name__)
DEEPSEEK = "https://api.deepseek.com"
OPENROUTER = "https://openrouter.ai/api/v1"
# Seconds to wait for a first response while another route is available.
PATIENCE = {"stream": 12, "whole": 18}
# Maximum number of seconds between two events of a stream.
GAP = 20
# Seconds a route is paused after each status. Other failures use BRIEF.
REST = {401: 300, 402: 300, 403: 300, 404: 300, 429: 60}
BRIEF = 30
# Statuses that affect every route of an account. None stands for a missing response.
ACCOUNT = {None, 401, 402}

THINKING_MODEL = "gemini-3.8-flash"
REVIEW_MODEL = "gemini-helium"
# In a comparison on five notes, V4.1 Flash was more accurate than V4 Pro and over twice as fast.
# Pro is the fallback if Flash is unavailable.
FLASH, PRO = "deepseek-flash", "deepseek-v4-pro"
# The same model at other hosts. The second name is the fallback.
HOSTED = ["deepseek/deepseek-v4.1-flash-1214", "~deepseek/deepseek-flash-latest"]
# Open-weight models for the last route.
OPEN = [
    "z-ai/glm-5.3:free",
    "nvidia/nemotron-3.5-super-vl:free",
    "prime-intellect/intellect-4:free",
]


class RouteError(Exception):
    """A failed model request. Provider messages are left out, as they can contain note text."""

    def __init__(self, status: int | None = None, wait: float = 0):
        super().__init__(f"status {status}")
        self.status_code, self.wait = status, wait


# Field names that hosts use for the reasoning of a model.
REASONING = ("reasoning_content", "reasoning_details", "reasoning")


class Google:
    """Google's Interactions API. Requests already have its format."""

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
    """Translate requests to the chat completions format. Subclasses add provider options."""

    def __init__(self, http: httpx.AsyncClient, models: list[str] | None = None):
        self.http, self.models = http, models

    def options(self, request: dict) -> dict:
        raise NotImplementedError

    def shape(self, schema: dict) -> dict:
        raise NotImplementedError

    def name(self, request: dict) -> str:
        return self.models[0]

    def path(self, body: dict) -> str:
        return "/chat/completions"

    def effort(self, request: dict) -> str:
        """Return the reasoning effort for a request.

        Answers about a note include written reasoning. With hidden reasoning on top, DeepSeek
        took three times as long without a better result, so it is turned off for them.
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
            # A truncated or filtered answer is a request error. The rest counts as an outage.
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
            # DeepSeek can't be forced to call a tool while reasoning is on. Plain text is
            # treated as a finish call, so it goes through the same checks.
            calls = [
                SimpleNamespace(
                    type="function_call",
                    id=f"said{len(request['input'])}",
                    name="finish",
                    arguments={"answer": text},
                )
            ]
        # DeepSeek requires the reasoning to be returned unchanged in the next round. Hosts
        # send it as blocks or as plain text, under different field names.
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
        """Convert stream chunks to the event format of Google's client."""
        reason = spent = model = None
        async for line in response.aiter_lines():
            # Lines that start with a colon are keep-alive comments.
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
                # Strict answers arrive as function call arguments.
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
                # Reasoning counts towards the same limit, so it is doubled to avoid cut answers.
                body["max_tokens"] *= 2
                # DeepSeek's JSON mode needs an example. Other hosts enforce the schema, but may
                # not show its descriptions to the model.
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
                # send() accepts plain text as well, but without links to the sources.
                system += (
                    "\n\nReply only with function calls, never in plain text. finish carries "
                    "your answer, with the ids it rests on in items."
                )
                # Only finish is available in the last round.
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
        )

    async def aclose(self):
        await self.http.aclose()


class DeepSeek(Chat):
    """DeepSeek's own API. Strict mode returns answers through a required function call.

    This beta feature is the closest the API comes to enforcing a schema. It does not enforce the
    order of the fields, so the instructions list it: the reasoning has to come before the decision.
    JSON mode only guarantees valid JSON, so the whole schema is added to the instructions there.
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
        schema = inline(shape["schema"])
        answer = {
            "name": "answer",
            "description": "Hand in your answer.",
            "strict": True,
            "parameters": schema,
        }
        ordered = (
            "\n\nInside your own sentences, quote words with “these marks”. A plain double quote "
            "would end the text. Write the fields of your answer in exactly this order. Each one "
            "builds on those before it, so never write a decision before its reasoning:\n"
            + order(schema)
        )
        system = request["system_instruction"] + ordered
        return {
            **super().body(
                {**request, "response_format": None, "system_instruction": system}
            ),
            "reasoning_effort": self.effort(request),
            "tools": [{"type": "function", "function": answer}],
            "tool_choice": {"type": "function", "function": {"name": "answer"}},
        }

    def path(self, body: dict) -> str:
        strict = isinstance(body.get("tool_choice"), dict)
        return ("/beta" if strict else "") + super().path(body)


class OpenRouter(Chat):
    """OpenRouter's API. Without a list of models, requests go to Gemini."""

    def options(self, request: dict) -> dict:
        return {
            "models": self.models or [self.name(request)],
            "reasoning": {"effort": self.effort(request)},
            # Use only hosts that support the schema and the tools.
            "provider": {"require_parameters": True},
        }

    def shape(self, schema: dict) -> dict:
        answer = {"name": "answer", "strict": True, "schema": schema}
        return {"type": "json_schema", "json_schema": answer}

    def name(self, request: dict) -> str:
        return self.models[0] if self.models else "google/" + request["model"]


def messages(turns) -> list[dict]:
    """Convert a conversation to chat messages. A reply can hold reasoning and several calls."""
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
    """Parse tool arguments. Invalid JSON becomes an empty object, which the tool then rejects."""
    try:
        value = json.loads(text or "{}")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def inline(schema, definitions=None):
    """Replace references with their definitions, as not every host supports them."""
    if isinstance(schema, list):
        return [inline(item, definitions) for item in schema]
    if not isinstance(schema, dict):
        return schema
    definitions = schema.get("$defs", definitions)
    if "$ref" in schema:
        rest = {k: v for k, v in schema.items() if k != "$ref"}
        schema = {**definitions[schema["$ref"].rsplit("/", 1)[-1]], **rest}
    return {k: inline(v, definitions) for k, v in schema.items() if k != "$defs"}


def order(schema: dict) -> str:
    """List the fields of a schema in their order, for example "title, tasks (why, owner)"."""
    if "anyOf" in schema:
        return order(schema["anyOf"][0])
    if schema.get("type") == "array":
        return order(schema["items"])
    return ", ".join(
        f"{name} ({inner})" if (inner := order(value)) else name
        for name, value in schema.get("properties", {}).items()
    )


def example(schema: dict, inner=False):
    """Build an example answer from a schema, without values that could be mistaken for facts.

    Optional objects in list items are null, so the model doesn't add them to every item.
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
        # Errors that occur after the headers were sent have their status in the body.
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
        # A rejected request is a problem of its content, so the route stays available.
        if status != 400:
            wait = getattr(exc, "wait", 0) or REST.get(status, BRIEF)
            self.until = monotonic() + min(wait, 600)


# The route that serves the current request, and the routes that failed for it.
serving: ContextVar[tuple["Relay", Route] | None] = ContextVar("serving", default=None)
avoided: ContextVar[frozenset[Route]] = ContextVar("avoided", default=frozenset())


def distrust() -> bool:
    """Skip the current route for the rest of the request. Returns False if no other is left."""
    if not (now := serving.get()):
        return False
    relay, route = now
    failed = avoided.get() | {route}
    same = set(relay.sharing(route))
    # After two failures of one provider, prefer another provider that is available.
    if len(failed & same) > 1 and any(r.ready for r in {*relay.routes} - failed - same):
        failed |= same
    avoided.set(failed)
    return relay.others(route)


class Relay:
    def __init__(self, routes: list[Route]):
        self.routes = routes
        # Mirrors Google's client, which is called as client.aio.interactions.create.
        self.aio = SimpleNamespace(interactions=self)

    @property
    def quick(self) -> bool:
        """Whether the next route is fast enough to read a note twice."""
        service = self.order()[0].service
        return isinstance(service, DeepSeek) and service.strict

    def order(self) -> list[Route]:
        """Sort available routes first, and routes that failed for this request after others."""
        return sorted(self.routes, key=lambda r: (not r.ready, r in avoided.get()))

    def others(self, route: Route) -> bool:
        return any(r is not route and r not in avoided.get() for r in self.routes)

    def sharing(self, route: Route) -> list[Route]:
        """Return the routes that depend on the same account and service."""
        if not isinstance(route.service, DeepSeek):
            return [route]
        http = route.service.http
        return [r for r in self.routes if getattr(r.service, "http", None) is http]

    async def create(self, **request):
        now = serving.get()
        # Signed reasoning is only valid for the model that wrote it.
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
            # During a conversation, the agent can start over with another model.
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
            except Exception as exc:  # noqa: BLE001 - every failure leads to the next route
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
                # Temporary errors take priority, because the caller may retry after them.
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
        """Open a stream and wait for its first content."""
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
    """A running stream. If it breaks off, the route is paused and the agent starts again."""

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
                    # An empty answer is a failure as long as another route is available.
                    raise RouteError(502)
            yield item

    async def watched(self):
        for item in self.early:
            yield item
        while self.early[-1].event_type != "interaction.completed":
            try:
                async with asyncio.timeout(GAP):
                    item = await anext(self.source, None)
            except Exception as exc:  # noqa: BLE001 - connection errors vary by client
                self.route.rest(exc)
                LOG.warning("%s broke off (%s)", self.route.name, type(exc).__name__)
                raise RouteError(502) from None
            if item is None:
                return
            yield item


def connect() -> Relay | None:
    """Create a route for each configured API key, in order of priority."""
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
        # Fallback that doesn't depend on the beta endpoint.
        routes.append(Route("DeepSeek in JSON mode", DeepSeek(direct, [FLASH])))
        routes.append(Route("DeepSeek Pro", DeepSeek(direct, [PRO])))
    if router := http("OPENROUTER", OPENROUTER):
        # The same model at other hosts.
        routes.append(Route("DeepSeek on OpenRouter", OpenRouter(router, HOSTED)))
    if google := os.getenv("GEMINI_API_KEY"):
        # The client only repeats failed requests if there is no other route.
        retry = types.HttpRetryOptions(attempts=1 if routes else 3)
        client = genai.Client(
            api_key=google, http_options=types.HttpOptions(retry_options=retry)
        )
        routes.append(Route("Gemini on Google", Google(client)))
    if router:
        routes.append(Route("Gemini on OpenRouter", OpenRouter(router)))
        routes.append(Route("Open models", OpenRouter(router, OPEN)))
    # Routes whose name starts with MIRA_FIRST_MODEL move to the front, for example "gemini".
    first = os.getenv("MIRA_FIRST_MODEL", "").strip().lower()
    routes.sort(key=lambda route: not route.name.lower().startswith(first))
    return Relay(routes) if routes else None
