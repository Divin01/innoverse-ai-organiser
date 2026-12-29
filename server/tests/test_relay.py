"""Routing and failover between providers, tested with scripted HTTP responses."""

import asyncio
import json
import logging
from types import SimpleNamespace

import httpx
import pytest

from ..mira import agent, relay
from ..mira.agent import DEFAULT_MODEL, THINK_SCHEMA, analyse, resume
from ..mira.assistant import respond
from ..mira.relay import (
    FLASH,
    HOSTED,
    OPEN,
    PRO,
    DeepSeek,
    Google,
    OpenRouter,
    Relay,
    Route,
)
from .test_assistant import edits, question
from .test_reflection import (
    DECIDED,
    DEMO,
    FOUND,
    NOTHING,
    SMALL,
    Model,
    draft,
    edit,
    meeting,
    outcome,
    paused,
    reply,
)


def sse(*chunks):
    lines = [": keep-alive"]
    lines += ["data: " + json.dumps(chunk) for chunk in chunks]
    return httpx.Response(200, text="\n\n".join([*lines, "data: [DONE]", ""]))


def chunk(finish=None, **delta):
    return {"model": "host/model", "choices": [{"delta": delta, "finish_reason": finish}]}  # fmt: skip


def written(answer, finish="stop"):
    """A streamed answer in two chunks, preceded by reasoning."""
    text = answer if isinstance(answer, str) else json.dumps(answer)
    spent = {
        "prompt_tokens": 5000,
        "completion_tokens": 700,
        "prompt_tokens_details": {"cached_tokens": 1000},
        "completion_tokens_details": {"reasoning_tokens": 200},
    }
    half = len(text) // 2
    return sse(
        chunk(reasoning_content="Hm.", content=None),
        chunk(content=text[:half]),
        chunk(content=text[half:]),
        {**chunk(finish), "usage": spent},
    )


def handed_in(answer, finish="tool_calls"):
    """The same answer as arguments of the strict function call."""
    text = json.dumps(answer)
    half = len(text) // 2
    pieces = [{"name": "answer", "arguments": ""}, *({"arguments": t} for t in (text[:half], text[half:]))]  # fmt: skip
    return sse(
        *(chunk(tool_calls=[{"index": 0, "function": p}]) for p in pieces),
        chunk(finish, content=""),
    )


def called(*calls, text=None, finish="tool_calls", **reasoning):
    tool_calls = [
        {"id": f"id{i}", "type": "function", "function": {"name": name, "arguments": arguments if isinstance(arguments, str) else json.dumps(arguments)}}
        for i, (name, arguments) in enumerate(calls)
    ]  # fmt: skip
    message = {"content": text, "tool_calls": tool_calls, **reasoning}  # fmt: skip
    return httpx.Response(
        200,
        # Hosts send empty lines as keep-alive before the answer.
        text="\n\n"
        + json.dumps(
            {
                "model": "host/model",
                "choices": [{"message": message, "finish_reason": finish}],
            }
        ),
    )


class Host:
    """Returns one scripted response per request and records the requests."""

    def __init__(self, *responses, service=DeepSeek, models=(FLASH,), **how):
        self.responses, self.sent, self.paths = list(responses), [], []
        http = httpx.AsyncClient(
            base_url="http://router/v1", transport=httpx.MockTransport(self.play)
        )
        self.service = service(http, models and list(models), **how)

    async def play(self, request):
        self.paths.append(request.url.path)
        self.sent.append(json.loads(request.content))
        step = self.responses.pop(0)
        if isinstance(step, Exception):
            raise step
        if callable(step):
            await step()
        return step


def chain(*services):
    names = ["first", "second", "third", "fourth"]
    return Relay([Route(n, getattr(s, "service", s)) for n, s in zip(names, services)])


def collect(steps):
    async def run():
        return [event async for event in steps]

    return asyncio.run(run())


def organise(client, note=None):
    return collect(analyse(client, DEFAULT_MODEL, note or meeting()))


def ask(client, text="Move the venue to Friday"):
    return collect(respond(client, DEFAULT_MODEL, question(text)))[-1]


def genuine(events):
    """Whether the draft comes from a model and contains the expected decisions."""
    assert events[-1]["draft"].get("mode") != "extractive"
    return outcome(events) == DECIDED


def test_deepseek_answers_through_a_strict_call():
    found = handed_in(draft(*FOUND))
    host = Host(found, found, handed_in(NOTHING), strict=True)
    assert genuine(organise(chain(host)))
    assert host.paths == ["/v1/beta/chat/completions"] * 3
    for body in host.sent:
        [tool] = body["tools"]
        assert body["tool_choice"] == {"type": "function", "function": {"name": "answer"}}  # fmt: skip
        # A required call can't be combined with hidden reasoning.
        assert body["reasoning_effort"] == "none" and "response_format" not in body
        assert tool["function"]["strict"] and "$ref" not in json.dumps(tool)
        # The schema is part of the call, so the instructions don't repeat it.
        assert "EXAMPLE JSON" not in body["messages"][0]["content"]
    # Strict mode doesn't enforce the order of the fields, so the instructions list it.
    fields = host.sent[0]["messages"][0]["content"].rsplit("\n", 1)[-1]
    assert fields.startswith("work (what, last_word, ended), reflection (question, ")
    assert "tasks (why, title, excerpt, owner, due, " in fields

    def complete(schema):
        """Whether all fields are required and listed, as strict mode expects."""
        if isinstance(schema, list):
            return all(map(complete, schema))
        if not isinstance(schema, dict):
            return True
        whole = schema.get("type") != "object" or (
            schema["additionalProperties"] is False
            and schema["required"] == list(schema["properties"])
        )
        return whole and all(map(complete, schema.values()))

    assert all(complete(b["tools"][0]["function"]["parameters"]) for b in host.sent)


def test_json_mode_describes_the_schema_in_the_instructions():
    host = Host(written(draft(*FOUND)), written(NOTHING))
    assert genuine(organise(chain(host)))
    first, second = host.sent
    assert host.paths == ["/v1/chat/completions"] * 2
    assert first["model"] == second["model"] == "deepseek-flash"
    assert first["reasoning_effort"] == "none" and first["stream"] is True
    assert first["response_format"] == {"type": "json_object"}
    # JSON mode needs the schema and an example after the instructions.
    system = first["messages"][0]["content"]
    written_out = system.split("in this order:\n", 1)[1].split("\n", 1)[0]
    schema = json.loads(written_out)
    assert "$ref" not in written_out
    task = schema["properties"]["tasks"]["items"]
    assert task["required"] == list(task["properties"]) and "title" in task["required"]
    assert "The final timing words exactly as written" in system
    # The example only contains placeholders.
    sample = json.loads(system.rsplit("\n", 1)[-1])
    assert list(sample) == list(schema["properties"])
    assert list(sample["tasks"][0]) == task["required"]
    assert sample["tasks"][0]["owner"] == sample["tasks"][0]["date"] == "…"
    # Optional questions are null in the example.
    assert sample["tasks"][0]["ask"] is None and sample["work"]
    assert json.loads(first["messages"][1]["content"])["text"] == meeting().text


def test_other_hosts_must_enforce_the_schema():
    host = Host(written(draft(*FOUND)), written(NOTHING), service=OpenRouter, models=HOSTED)  # fmt: skip
    assert genuine(organise(chain(host)))
    [first, _] = host.sent
    assert first["models"] == HOSTED and "model" not in first
    assert first["reasoning"] == {"effort": "none"}
    assert first["provider"] == {"require_parameters": True}
    shape = first["response_format"]["json_schema"]
    assert shape["strict"] and "$ref" not in json.dumps(shape)
    assert shape["schema"]["additionalProperties"] is False


def slow():
    return asyncio.sleep(5)


@pytest.mark.parametrize(
    "broken",
    [
        httpx.Response(402, json={"error": {"code": 402, "message": "private"}}),
        httpx.Response(429, headers={"retry-after": "7"}),
        httpx.Response(503),
        httpx.Response(400),
        httpx.ConnectError("down"),
        slow,
        # Status 200, but the answer is missing or incomplete.
        sse({"error": {"code": 429, "message": "private"}, "choices": []}),
        sse(chunk(content='{"title": "Kick'), {"error": {"code": 502}, "choices": []}),
        written(json.dumps(draft(*FOUND))[:300], "length"),
        written(json.dumps(draft(*FOUND))[:300], "insufficient_system_resource"),
        # Empty, only spaces, not JSON, or JSON with another schema.
        written("", "stop"),
        written("     "),
        written("Sure! Here are the tasks."),
        written({"title": "Kickoff", "tasks": "none"}),
    ],
    ids=lambda b: getattr(b, "__name__", None) or type(b).__name__,
)
def test_every_failure_is_handled_by_the_next_route(broken, monkeypatch, caplog):
    monkeypatch.setitem(relay.PATIENCE, "stream", 0.1)
    first, second = Host(broken), Host(written(draft(*FOUND)), written(NOTHING))
    # The second model completes the request, including the reread.
    first.responses += [httpx.Response(503)] * 3
    assert genuine(organise(chain(first, second)))
    assert "private" not in caplog.text and "Marcus" not in caplog.text


def test_a_failed_reread_is_repeated_by_the_next_model():
    first = Host(written(draft(*FOUND)), written("oops"), httpx.Response(503))
    second = Host(written(NOTHING))
    events = organise(chain(first, second))
    assert genuine(events) and "unchecked" not in events[-1]["draft"]
    assert len(second.sent) == 1


def test_google_takes_over_with_the_same_request():
    google = Google(Model(draft(*FOUND), NOTHING))
    down = Host(httpx.Response(402))
    assert genuine(organise(chain(down, google)))
    # The reread skips the route that failed before.
    assert len(down.sent) == 1 and len(google.client.requests) == 2


def test_rules_are_used_if_every_route_fails():
    hosts = [Host(*[httpx.Response(402)] * 4) for _ in range(3)]
    events = organise(chain(*hosts))
    assert events[-1]["draft"]["mode"] == "extractive"
    # A refused account is not asked again for the same note.
    assert [len(h.sent) for h in hosts] == [1, 1, 1]


def test_a_failed_route_is_paused_and_used_again():
    async def run():
        first, second = Host(httpx.Response(429), written("{}")), Host(*[written("{}") for _ in range(2)])  # fmt: skip
        line = chain(first, second)

        async def once():
            request = {"model": "m", "input": "json", "system_instruction": "", "stream": True, "timeout": 5, "generation_config": {"max_output_tokens": 9, "thinking_level": "low"}}  # fmt: skip
            async with await line.create(**request) as answer:
                return [e.event_type async for e in answer][-1]

        assert await once() == await once() == "interaction.completed"
        assert [len(first.sent), len(second.sent)] == [1, 2]
        assert [r.ready for r in line.routes] == [False, True]
        line.routes[0].until = 0
        await once()
        assert len(first.sent) == 2
        # If all routes are paused, they are still tried in order.
        for route in line.routes:
            route.until = float("inf")
        assert [r.name for r in line.order()] == ["first", "second"]

    asyncio.run(run())


def test_answers_are_kept_during_an_outage():
    moved = {**DEMO, "date": "2027-01-12", "ask": None}
    second = Host(written(edit(0, moved)))
    line = chain(Host(httpx.Response(503)), second)
    events = collect(resume(line, DEFAULT_MODEL, reply(paused(), "2027-01-12")))
    assert outcome(events)[0][1] == "2027-01-12" and len(second.sent) == 1


MOVE = ("edit_tasks", {"tasks": ["T1"], "date": "2027-01-08"})
DONE = ("finish", {"answer": "Friday it is.", "plan": "ready"})


@pytest.mark.parametrize(
    "why",
    [
        {"reasoning_content": "They mean T1."},
        {"reasoning_details": [{"type": "reasoning.text", "text": "Hm."}]},
        {"reasoning": "They mean T1."},
        {"reasoning": "Hm.", "reasoning_details": [{"type": "x", "data": "signed"}]},
        {},
    ],
)
def test_ask_mira_uses_tools_and_keeps_the_reasoning(why):
    host = Host(called(MOVE, **why), called(DONE))
    result = ask(chain(host))
    assert edits(result) == {"venue": {"date": "2027-01-08"}} and not result["local"]
    first, second = host.sent
    # DeepSeek doesn't support a required call while reasoning is on.
    assert first["tool_choice"] == "auto" and "response_format" not in first
    assert first["reasoning_effort"] == "low"
    assert "Reply only with function calls" in first["messages"][0]["content"]
    assert host.paths == ["/v1/chat/completions"] * 2
    assert first["tools"][0]["function"]["name"] and first["tools"][0]["type"] == "function"  # fmt: skip
    _, asked, said, told = second["messages"]
    assert asked["role"] == "user" and "Move the venue" in asked["content"]
    # DeepSeek requires its reasoning in the next round. It is returned once and unchanged.
    returned = {k: v for k, v in said.items() if k.startswith("reasoning")}
    best = "reasoning_details" if "reasoning_details" in why else next(iter(why), "")
    assert returned == ({best: why[best]} if why else {})
    assert json.loads(said["tool_calls"][0]["function"]["arguments"]) == MOVE[1]
    assert told["role"] == "tool" and told["tool_call_id"] == "id0"


@pytest.mark.parametrize(
    "broken",
    [
        httpx.Response(503),
        httpx.Response(200, json={"error": {"code": 502, "message": "private"}}),
        called(),
        called(text="  "),
        called(text="It is", finish="length"),
        called(DONE, finish="insufficient_system_resource"),
        slow,
    ],
    ids=["down", "late error", "silent", "spaces", "cut", "interrupted", "slow"],
)
def test_ask_mira_starts_over_with_another_model(broken, monkeypatch):
    monkeypatch.setitem(relay.PATIENCE, "whole", 0.1)
    # The first model fails during a plan. Its unfinished plan is discarded.
    first = Host(called(("delete_tasks", {"tasks": ["T1"]})), broken)
    second = Host(called(MOVE, DONE))
    result = ask(chain(first, second))
    assert edits(result) == {"venue": {"date": "2027-01-08"}} and not result["local"]
    assert len(second.sent[0]["messages"]) == 2
    assert "private" not in json.dumps(result)


def test_plain_text_counts_as_the_finish_call():
    host = Host(called(MOVE), called(text="Friday it is.", reasoning_content="Hm."))
    result = ask(chain(host))
    assert edits(result) == {"venue": {"date": "2027-01-08"}}
    assert result["answer"] == "Friday it is." and not result["local"]


def test_the_last_round_only_offers_finish():
    look = called(("find_tasks", {"query": "venue"}), reasoning_content="Hm.")
    host = Host(*[look] * 7, called(DONE))
    ask(chain(host))
    offered = [[t["function"]["name"] for t in r["tools"]] for r in host.sent]
    assert len(offered[0]) > 10 and offered[-1] == ["finish"]


def test_invalid_arguments_are_returned_to_the_model():
    host = Host(called(("edit_tasks", '{"tasks": ["T1"')), called(MOVE, DONE))
    assert edits(ask(chain(host))) == {"venue": {"date": "2027-01-08"}}
    assert "error" in host.sent[1]["messages"][-1]["content"]


def test_the_log_names_the_model_and_its_tokens(caplog):
    caplog.set_level(logging.INFO, "mira.usage")
    organise(chain(Host(written(draft(*FOUND)), written(NOTHING), service=OpenRouter)))
    assert "host/model: 5,000 in (1,000 cached), 500 out, 200 thinking" in caplog.text


def test_routes_follow_the_configured_keys(monkeypatch):
    for name in ("DEEPSEEK", "OPENROUTER", "GEMINI"):
        monkeypatch.delenv(f"{name}_API_KEY", raising=False)
        monkeypatch.delenv(f"{name}_BASE_URL", raising=False)

    def names():
        return [r.name for r in relay.connect().routes]

    assert relay.connect() is None
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    assert names() == ["Gemini on Google"]
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test")
    direct = ["DeepSeek", "DeepSeek in JSON mode", "DeepSeek Pro"]
    assert names() == [*direct, "Gemini on Google"]
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    assert names() == [
        *direct,
        "DeepSeek on OpenRouter",
        "Gemini on Google",
        "Gemini on OpenRouter",
        "Open models",
    ]
    addresses = [str(r.service.http.base_url) for r in relay.connect().routes[2:4]]
    assert addresses == ["https://api.deepseek.com", "https://openrouter.ai/api/v1/"]
    monkeypatch.setenv("MIRA_FIRST_MODEL", "Gemini")
    assert names()[:3] == ["Gemini on Google", "Gemini on OpenRouter", "DeepSeek"]
    # OpenRouter accepts at most three models per request.
    assert len(HOSTED) <= 3 and len(OPEN) <= 3


def test_schema_references_are_replaced():
    text = json.dumps(relay.inline(THINK_SCHEMA))
    assert "$ref" not in text and "$defs" not in text
    assert SimpleNamespace(**relay.arguments("[1]")) == SimpleNamespace()


def test_a_blank_answer_is_repeated_by_deepseek():
    flash = Host(written("   "))
    pro = Host(written(draft(*FOUND)), written(NOTHING), models=[PRO])
    gemini = Host(service=OpenRouter, models=None)
    assert genuine(organise(chain(flash, pro, gemini)))
    assert [r["model"] for r in pro.sent] == ["deepseek-v4-pro"] * 2
    assert not gemini.sent


def test_two_readings_of_a_long_note_are_compared():
    slip = {**FOUND[0], "owner": "Priya"}
    host = Host(handed_in(draft(*FOUND)), handed_in(draft(slip, *FOUND[1:])), handed_in(NOTHING), strict=True)  # fmt: skip
    assert genuine(organise(chain(host)))
    first, other, reread = [json.loads(b["messages"][1]["content"]) for b in host.sent]
    # Both readings are independent. The reread compares them.
    assert first == other and "second_reading" not in first
    assert reread["second_reading"]["tasks"][0]["owner"] == "Priya"
    assert reread["draft"][0]["owner"] == FOUND[0]["owner"]


@pytest.mark.parametrize("broken", [httpx.Response(503), written("   "), slow])
def test_the_second_reading_is_optional(broken, monkeypatch):
    monkeypatch.setattr(agent, "OTHER_WAITS", 0.1)
    host = Host(handed_in(draft(*FOUND)), broken, handed_in(NOTHING), strict=True)
    assert genuine(organise(chain(host)))
    assert "second_reading" not in host.sent[2]["messages"][1]["content"]


def test_a_short_note_is_read_once():
    asked = {**DEMO, "ask": None, "due": None, "date": None, "named": None}
    host = Host(handed_in(draft(asked)), handed_in(NOTHING), strict=True)
    assert "draft" in organise(chain(host), meeting(SMALL))[-1]
    assert len(host.sent) == 2


def test_only_a_fast_model_reads_twice():
    for how in ({}, {"service": OpenRouter, "models": OPEN}):
        host = Host(written(draft(*FOUND)), written(NOTHING), **how)
        assert genuine(organise(chain(host))) and len(host.sent) == 2


@pytest.mark.parametrize("available", [True, False])
def test_two_blank_answers_lead_to_another_provider(available):
    blank = written("  ")
    direct = Host(blank, blank, written(draft(*FOUND)), written(NOTHING))
    twins = [DeepSeek(direct.service.http, [m]) for m in (FLASH, PRO)]
    replies = [written(draft(*FOUND)), written(NOTHING)] if available else [httpx.Response(402)]  # fmt: skip
    other = Host(*replies, service=OpenRouter, models=HOSTED)
    assert genuine(organise(chain(direct, *twins, other)))
    # If the other provider refuses the request, DeepSeek is asked again.
    assert [len(direct.sent), len(other.sent)] == ([2, 2] if available else [4, 1])


def test_backups_are_not_called_while_deepseek_works():
    gemini = Host(service=OpenRouter, models=None)
    last = Host(service=OpenRouter, models=OPEN)
    line = chain(Host(written(draft(*FOUND)), written(NOTHING)), gemini, last)
    assert genuine(organise(line))
    line = chain(Host(called(MOVE, DONE)), gemini, last)
    assert edits(ask(line)) == {"venue": {"date": "2027-01-08"}}
    assert gemini.sent == last.sent == []


@pytest.mark.parametrize(
    ("broken", "asked"),
    [(slow, 0), (httpx.Response(402), 0), (httpx.Response(503), 1)],
    ids=["silent", "refused", "overloaded"],
)
def test_an_account_failure_pauses_all_its_routes(broken, asked, monkeypatch):
    monkeypatch.setitem(relay.PATIENCE, "stream", 0.1)
    direct = Host(broken, httpx.Response(503))
    pro = DeepSeek(direct.service.http, [PRO])
    other = Host(written(draft(*FOUND)), written(NOTHING), service=OpenRouter, models=HOSTED)  # fmt: skip
    line = chain(direct, pro, other)
    assert genuine(organise(line))
    # An overload affects one model. A missing response or a refusal affects the account.
    assert [r["model"] for r in direct.sent] == [FLASH, PRO][: 1 + asked]
    assert [r.ready for r in line.routes] == [False, False, True]


def test_the_open_models_answer_if_all_others_fail():
    deepseek = Host(httpx.Response(503))
    gemini = Host(httpx.Response(402), service=OpenRouter, models=None)
    last = Host(written(draft(*FOUND)), written(NOTHING), service=OpenRouter, models=OPEN)  # fmt: skip
    assert genuine(organise(chain(deepseek, gemini, last)))
    assert len(gemini.sent) == 1 and len(last.sent) == 2
    # Gemini follows the schema without an example in the instructions.
    [asked] = gemini.sent
    assert asked["models"] == ["google/gemini-3.8-flash"]
    assert "EXAMPLE JSON" not in asked["messages"][0]["content"]
