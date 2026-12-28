"""When a model fails in any way, another real model finishes the same request."""

import asyncio
import json
import logging
from datetime import datetime
from types import SimpleNamespace

import httpx
import pytest

from ..mira import agent, relay
from ..mira.agent import DEFAULT_MODEL, THINK_SCHEMA, analyse, resume
from ..mira.assistant import respond
from ..mira.relay import (
    FLASH,
    FREE,
    HOSTED,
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
    """An answer in two pieces after some reasoning, as a host streams it."""
    text = answer if isinstance(answer, str) else json.dumps(answer)
    spent = {
        "prompt_tokens": 5000,
        "completion_tokens": 700,
        "cost": 0.0012,
        "prompt_tokens_details": {"cached_tokens": 1000},
        "prompt_cache_hit_tokens": 1000,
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
    """The same answer as the arguments of the strict call."""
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
        # Empty lines keep the connection open until the answer is there.
        text="\n\n"
        + json.dumps(
            {
                "model": "host/model",
                "choices": [{"message": message, "finish_reason": finish}],
            }
        ),
    )


class Host:
    """Plays one response per request and keeps what it was sent."""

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
    """A model decided this, not the fixed rules."""
    assert events[-1]["draft"].get("mode") != "extractive"
    return outcome(events) == DECIDED


def test_deepseek_hands_in_every_answer_through_a_strict_call():
    found = handed_in(draft(*FOUND))
    host = Host(found, found, handed_in(NOTHING), strict=True)
    assert genuine(organise(chain(host)))
    assert host.paths == ["/v1/beta/chat/completions"] * 3
    for body in host.sent:
        [tool] = body["tools"]
        assert body["tool_choice"] == {"type": "function", "function": {"name": "answer"}}  # fmt: skip
        # A forced call and silent thinking exclude each other. The answer holds the reasoning.
        assert body["reasoning_effort"] == "none" and "response_format" not in body
        assert tool["function"]["strict"] and "$ref" not in json.dumps(tool)
        # The call carries the schema, so the instructions don't pay for it twice.
        assert "EXAMPLE JSON" not in body["messages"][0]["content"]

    def complete(schema):
        """DeepSeek refuses a schema with an optional or an unlisted field."""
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


def test_without_the_beta_deepseek_is_shown_the_exact_shape():
    host = Host(written(draft(*FOUND)), written(NOTHING))
    assert genuine(organise(chain(host)))
    first, second = host.sent
    assert host.paths == ["/v1/chat/completions"] * 2
    assert first["model"] == second["model"] == "deepseek-flash"
    assert first["reasoning_effort"] == "none" and first["stream"] is True
    assert first["response_format"] == {"type": "json_object"}
    # The schema and an example follow the instructions. JSON mode needs both.
    system = first["messages"][0]["content"]
    written_out = system.split("in this order:\n", 1)[1].split("\n", 1)[0]
    schema = json.loads(written_out)
    assert "$ref" not in written_out
    task = schema["properties"]["tasks"]["items"]
    assert task["required"] == list(task["properties"]) and "title" in task["required"]
    assert "The final timing words exactly as written" in system
    # DeepSeek asks for an example in the prompt. It holds no fact that could leak into a draft.
    sample = json.loads(system.rsplit("\n", 1)[-1])
    assert list(sample) == list(schema["properties"])
    assert list(sample["tasks"][0]) == task["required"]
    assert sample["tasks"][0]["owner"] == sample["tasks"][0]["date"] == "…"
    # A filled-in question would invite the model to ask one every time.
    assert sample["tasks"][0]["ask"] is None and sample["meeting_day"]["clues"]
    assert json.loads(first["messages"][1]["content"])["text"] == meeting().text


def test_other_hosts_have_to_enforce_the_shape():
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
        # The status was 200, but the answer never came or stopped halfway.
        sse({"error": {"code": 429, "message": "private"}, "choices": []}),
        sse(chunk(content='{"title": "Kick'), {"error": {"code": 502}, "choices": []}),
        written(json.dumps(draft(*FOUND))[:300], "length"),
        written(json.dumps(draft(*FOUND))[:300], "insufficient_system_resource"),
        # Blank, spaces only, not JSON, or JSON in another shape.
        written("", "stop"),
        written("     "),
        written("Sure! Here are the tasks."),
        written({"title": "Kickoff", "tasks": "none"}),
    ],
    ids=lambda b: getattr(b, "__name__", None) or type(b).__name__,
)
def test_every_kind_of_failure_ends_with_a_real_answer(broken, monkeypatch, caplog):
    monkeypatch.setitem(relay.PATIENCE, "stream", 0.1)
    first, second = Host(broken), Host(written(draft(*FOUND)), written(NOTHING))
    # Whatever is left of the note belongs to the second model, which also rereads it.
    first.responses += [httpx.Response(503)] * 3
    assert genuine(organise(chain(first, second)))
    assert "private" not in caplog.text and "Marcus" not in caplog.text


def test_a_failed_reread_is_done_by_the_next_model():
    first = Host(written(draft(*FOUND)), written("oops"), httpx.Response(503))
    second = Host(written(NOTHING))
    events = organise(chain(first, second))
    assert genuine(events) and "unchecked" not in events[-1]["draft"]
    assert len(second.sent) == 1


def test_google_takes_over_with_the_same_request():
    google = Google(Model(draft(*FOUND), NOTHING))
    down = Host(httpx.Response(402))
    assert genuine(organise(chain(down, google)))
    # The reread skips the service that has just failed instead of waiting for it again.
    assert len(down.sent) == 1 and len(google.client.requests) == 2


def test_rules_are_the_very_last_resort():
    hosts = [Host(*[httpx.Response(402)] * 4) for _ in range(3)]
    events = organise(chain(*hosts))
    assert events[-1]["draft"]["mode"] == "extractive"
    # Out of credits everywhere. Nobody is asked twice for the same note.
    assert [len(h.sent) for h in hosts] == [1, 1, 1]


def test_a_route_rests_and_comes_back():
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
        # If all of them rest, trying one is still better than giving up.
        for route in line.routes:
            route.until = float("inf")
        assert [r.name for r in line.order()] == ["first", "second"]

    asyncio.run(run())


def test_answers_to_questions_survive_an_outage():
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
    # DeepSeek refuses a forced call while it thinks.
    assert first["tool_choice"] == "auto" and "response_format" not in first
    assert first["reasoning_effort"] == "low"
    assert "Reply only with function calls" in first["messages"][0]["content"]
    assert host.paths == ["/v1/chat/completions"] * 2
    assert first["tools"][0]["function"]["name"] and first["tools"][0]["type"] == "function"  # fmt: skip
    _, asked, said, told = second["messages"]
    assert asked["role"] == "user" and "Move the venue" in asked["content"]
    # DeepSeek answers 400 when its reasoning is missing. It goes back once, in full.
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
    # The first model breaks down in the middle of a plan. None of that plan is kept.
    first = Host(called(("delete_tasks", {"tasks": ["T1"]})), broken)
    second = Host(called(MOVE, DONE))
    result = ask(chain(first, second))
    assert edits(result) == {"venue": {"date": "2027-01-08"}} and not result["local"]
    assert len(second.sent[0]["messages"]) == 2
    assert "private" not in json.dumps(result)


def test_plain_words_count_as_the_finish_call():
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


def test_broken_arguments_go_back_to_the_model():
    host = Host(called(("edit_tasks", '{"tasks": ["T1"')), called(MOVE, DONE))
    assert edits(ask(chain(host))) == {"venue": {"date": "2027-01-08"}}
    assert "error" in host.sent[1]["messages"][-1]["content"]


def test_the_log_names_the_model_that_answered_and_what_it_cost(caplog):
    caplog.set_level(logging.INFO, "mira.usage")
    organise(chain(Host(written(draft(*FOUND)), written(NOTHING), service=OpenRouter)))
    assert "host/model: 5,000 in (1,000 cached), 500 out, 200 thinking, $0.0012" in caplog.text  # fmt: skip


@pytest.mark.parametrize(
    ("now", "times"),
    [("2026-12-28 07:00", 2), ("2026-12-28 05:30", 1), ("2026-12-27 07:00", 1)],
    ids=["peak", "between peaks", "Sunday"],
)
def test_deepseek_prices_follow_the_hour(now, times, monkeypatch):
    clock = SimpleNamespace(
        now=lambda zone: datetime.fromisoformat(now).replace(tzinfo=zone)
    )
    monkeypatch.setattr(relay, "datetime", clock)
    spent = {
        "prompt_tokens": 2_000_000,
        "prompt_cache_hit_tokens": 1_000_000,
        "completion_tokens": 1_000_000,
    }
    cost = DeepSeek(None, [FLASH]).cost(spent)
    assert cost == pytest.approx(0.753 * times)


def test_routes_follow_the_keys(monkeypatch):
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
        "Free models",
    ]
    addresses = [str(r.service.http.base_url) for r in relay.connect().routes[2:4]]
    assert addresses == ["https://api.deepseek.com", "https://openrouter.ai/api/v1/"]
    monkeypatch.setenv("MIRA_FIRST_MODEL", "Gemini")
    assert names()[:3] == ["Gemini on Google", "Gemini on OpenRouter", "DeepSeek"]
    # A list may name three models, and the free route must never reach a paid one.
    assert len(HOSTED) <= 3 and len(FREE) <= 3
    assert all(name.endswith(":free") for name in FREE)


def test_references_are_written_out_completely():
    text = json.dumps(relay.inline(THINK_SCHEMA))
    assert "$ref" not in text and "$defs" not in text
    assert SimpleNamespace(**relay.arguments("[1]")) == SimpleNamespace()


def test_a_blank_answer_is_read_again_by_deepseek_itself():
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
    # Neither reader sees the other one. Only the reread compares them.
    assert first == other and "second_reading" not in first
    assert reread["second_reading"]["tasks"][0]["owner"] == "Priya"
    assert reread["draft"][0]["owner"] == FOUND[0]["owner"]


@pytest.mark.parametrize("broken", [httpx.Response(503), written("   "), slow])
def test_the_draft_goes_on_without_a_second_reading(broken, monkeypatch):
    monkeypatch.setattr(agent, "OTHER_WAITS", 0.1)
    host = Host(handed_in(draft(*FOUND)), broken, handed_in(NOTHING), strict=True)
    assert genuine(organise(chain(host)))
    assert "second_reading" not in host.sent[2]["messages"][1]["content"]


def test_a_short_note_is_read_once():
    asked = {**DEMO, "ask": None, "due": None, "date": None, "named": None}
    host = Host(handed_in(draft(asked)), handed_in(NOTHING), strict=True)
    assert "draft" in organise(chain(host), meeting(SMALL))[-1]
    assert len(host.sent) == 2


def test_only_a_quick_model_reads_twice():
    for how in ({}, {"service": OpenRouter, "models": FREE}):
        host = Host(written(draft(*FOUND)), written(NOTHING), **how)
        assert genuine(organise(chain(host))) and len(host.sent) == 2


@pytest.mark.parametrize("credit", [True, False])
def test_after_two_blank_answers_another_company_is_asked(credit):
    blank = written("  ")
    direct = Host(blank, blank, written(draft(*FOUND)), written(NOTHING))
    twins = [DeepSeek(direct.service.http, [m]) for m in (FLASH, PRO)]
    replies = [written(draft(*FOUND)), written(NOTHING)] if credit else [httpx.Response(402)]  # fmt: skip
    other = Host(*replies, service=OpenRouter, models=HOSTED)
    assert genuine(organise(chain(direct, *twins, other)))
    # Without credit there, DeepSeek gets the note back.
    assert [len(direct.sent), len(other.sent)] == ([2, 2] if credit else [4, 1])


def test_backups_cost_nothing_while_deepseek_works():
    gemini = Host(service=OpenRouter, models=None)
    free = Host(service=OpenRouter, models=FREE)
    line = chain(Host(written(draft(*FOUND)), written(NOTHING)), gemini, free)
    assert genuine(organise(line))
    line = chain(Host(called(MOVE, DONE)), gemini, free)
    assert edits(ask(line)) == {"venue": {"date": "2027-01-08"}}
    assert gemini.sent == free.sent == []


@pytest.mark.parametrize(
    ("broken", "asked"),
    [(slow, 0), (httpx.Response(402), 0), (httpx.Response(503), 1)],
    ids=["silent", "no credit", "overloaded"],
)
def test_an_outage_at_deepseek_is_only_waited_for_once(broken, asked, monkeypatch):
    monkeypatch.setitem(relay.PATIENCE, "stream", 0.1)
    direct = Host(broken, httpx.Response(503))
    pro = DeepSeek(direct.service.http, [PRO])
    other = Host(written(draft(*FOUND)), written(NOTHING), service=OpenRouter, models=HOSTED)  # fmt: skip
    line = chain(direct, pro, other)
    assert genuine(organise(line))
    # An overloaded model says nothing about the other one. Silence and an empty account do.
    assert [r["model"] for r in direct.sent] == [FLASH, PRO][: 1 + asked]
    assert [r.ready for r in line.routes] == [False, False, True]


def test_a_dead_gemini_does_no_harm():
    """The worst day: DeepSeek is down and Gemini has no credit. The free models still finish."""
    deepseek = Host(httpx.Response(503))
    gemini = Host(httpx.Response(402), service=OpenRouter, models=None)
    free = Host(written(draft(*FOUND)), written(NOTHING), service=OpenRouter, models=FREE)  # fmt: skip
    assert genuine(organise(chain(deepseek, gemini, free)))
    assert len(gemini.sent) == 1 and len(free.sent) == 2
    # Gemini takes the plain request, because it follows a schema without an example.
    [asked] = gemini.sent
    assert asked["models"] == ["google/gemini-3.8-flash"]
    assert "EXAMPLE JSON" not in asked["messages"][0]["content"]
