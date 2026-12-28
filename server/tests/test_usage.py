"""Every model call reports its tokens, and calls that cannot help are not made."""

import asyncio
import json
import logging
from datetime import date
from types import SimpleNamespace

import pytest

from ..mira import usage
from ..mira.agent import DEFAULT_MODEL, THINK_SCHEMA, resume
from ..mira.review import calendar, describe
from .test_assistant import Scripted, call, question, talk
from .test_reflection import (
    DEMO,
    FOUND,
    NOTHING,
    Model,
    Stream,
    collect,
    draft,
    edit,
    meeting,
    organise,
    outcome,
    paused,
    reply,
)


def spent(read, cached, wrote, thought):
    return SimpleNamespace(
        total_input_tokens=read,
        total_cached_tokens=cached,
        total_output_tokens=wrote,
        total_thought_tokens=thought,
    )


class Counted(Stream):
    """The last event of a stream carries the usage."""

    async def __aiter__(self):
        async for event in super().__aiter__():
            if event.event_type == "interaction.completed":
                event.interaction.usage = spent(6000, 0, 900, 300)
            yield event


def inside(work):
    with usage.request("organise") as calls:
        return work(), calls


def test_every_call_and_the_total_are_logged_without_the_note(caplog):
    caplog.set_level(logging.INFO, "mira.usage")
    model = Model(Counted(json.dumps(draft(*FOUND))), NOTHING)
    # Each collect() runs its own loop, so it copies the list this block put in place.
    events, calls = inside(lambda: organise(model, meeting()))
    assert events[-1]["type"] == "result"
    first, second, total = [r.getMessage() for r in caplog.records]
    assert "6,000 in (0 cached), 900 out, 300 thinking" in first
    # A call without numbers is still counted as a call.
    assert "no tokens reported" in second and len(calls) == 2
    assert total.startswith("organise total: 2 calls, 6,000 in")
    assert "Marcus" not in caplog.text and "failover" not in caplog.text


def test_ask_mira_reports_its_tokens_and_a_failed_call(caplog):
    caplog.set_level(logging.INFO, "mira.usage")

    class Paid(Scripted):
        async def create(self, **request):
            response = await super().create(**request)
            response.usage = spent(5000, 4500, 40, 10)
            return response

    talk(Paid([call("finish", answer="One.")]), question())
    assert "5,000 in (4,500 cached), 40 out, 10 thinking" in caplog.text
    talk(Scripted(RuntimeError("private words")), question())
    assert "no tokens reported" in caplog.text and "(RuntimeError)" in caplog.text
    assert "private words" not in caplog.text


class Broke(Exception):
    status_code = 402


def test_an_empty_balance_is_not_asked_twice():
    model = Model(Broke(), draft(*FOUND))
    events = organise(model, meeting())
    assert len(model.requests) == 1
    assert events[-1]["draft"]["mode"] == "extractive"


def test_an_expected_answer_needs_no_second_opinion_but_a_wider_change_does():
    moved = {**DEMO, "date": "2027-01-12", "ask": None}
    model = Model(edit(0, moved))
    events = collect(resume(model, DEFAULT_MODEL, reply(paused(), "2027-01-12")))
    assert len(model.requests) == 1 and outcome(events)[0][1] == "2027-01-12"
    # A new task or a new question came out of the answer, so it is read once more.
    asks = {**moved, "ask": {**DEMO["ask"], "field": "detail", "question": "Where?"}}
    for step in ({**NOTHING, "missed": [FOUND[0]]}, edit(0, asks), edit(0, None)):
        model = Model(step, NOTHING)
        collect(resume(model, DEFAULT_MODEL, reply(paused(), "2027-01-12")))
        assert len(model.requests) == 2, step


@pytest.mark.parametrize("day", ["2027-01-04", "2024-02-29", "2026-12-31"])
def test_the_short_calendar_still_names_every_day(day):
    seen = describe(meeting(day=day))
    days = []
    for week in seen["calendar"]:
        month = ""
        parts = iter(week.split())
        for part in parts:
            if part[0].isdigit():
                month = part
                part = next(parts)
            days.append(date.fromisoformat(f"{month}-{int(next(parts)):02}"))
            assert f"{days[-1]:%a}" == part
    assert len(days) == 31 * 7 and (days[-1] - days[0]).days == len(days) - 1
    # Every month within two years is either in those weeks or listed with its first weekday.
    assert seen["other months start on"].count(",") > 30
    assert calendar(date(2026, 12, 28), 1) == [
        "2026-12 Mon 28 Tue 29 Wed 30 Thu 31 2027-01 Fri 1 Sat 2 Sun 3"
    ]
    # Only the meeting can change between two rereads, so it follows the long parts.
    assert list(seen)[-1] == "meeting"


def test_the_schema_drops_labels_but_keeps_a_field_called_title():
    assert "title" not in THINK_SCHEMA
    assert "title" in THINK_SCHEMA["properties"]
    assert '"title": "' not in json.dumps(THINK_SCHEMA)


def test_requests_running_together_are_counted_apart():
    async def one(name, tokens):
        with usage.request(name) as calls:
            for _ in range(2):
                with usage.measured("model") as call:
                    await asyncio.sleep(0)
                    call.usage = spent(tokens, 0, 0, 0)
            return [c["input"] for c in calls]

    async def both():
        return await asyncio.gather(one("a", 1), one("b", 2))

    assert asyncio.run(both()) == [[1, 1], [2, 2]]
