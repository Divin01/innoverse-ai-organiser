"""Reproduce the inline-transcript failure without API credentials."""

import asyncio
from datetime import date
from pathlib import Path

import pytest

from ..mira.agent import DEFAULT_MODEL, analyse
from ..mira.extraction import Action, Extraction, NoteInput, open_requests, verified
from ..mira.meeting import actor_in, get_turns
from ..mira.reference import anchor
from ..mira.timing import resolve_due

ROLLOUT = (
    (Path(__file__).parents[2] / "tests" / "rollout.txt")
    .read_text(encoding="utf-8")
    .strip()
)


def note(text, ref="auto", day="2026-12-25"):
    return NoteInput(text=text, date=day, time="16:20", reference=ref)


def offline(request):
    async def run():
        return [event async for event in analyse(None, DEFAULT_MODEL, request)]

    return asyncio.run(run())


def test_inline_rollout_end_to_end():
    turns = get_turns(ROLLOUT)
    assert len(turns) == 10
    assert turns[5].time == "02:45" and not turns[5].speaker
    events = offline(note(ROLLOUT))
    assert events[0] == {"type": "reference", "date": "2027-01-04", "time": ""}
    draft = events[-1]["draft"]
    assert draft["people"] == ["Sipho", "Lerato", "Keagan"]
    assert draft["project"] == "Q1 Client Portal Rollout"
    tasks = draft["tasks"]
    assert [(t["timestamp"], t["owner"], t["date"]) for t in tasks] == [
        ("01:15", "Keagan", "2027-01-06"),
        ("01:15", "", ""),
        ("02:10", "Lerato", "2027-01-05"),
        ("03:45", "Keagan", "2027-01-07"),
        ("04:30", "Sipho", "2027-01-29"),
    ]
    assert all(
        t["excerpt"] in ROLLOUT and not t.get("time") and not t.get("ask")
        for t in tasks
    )
    assert "POPIA" in tasks[1]["title"]
    assert "1,000" in tasks[-1]["title"]


def test_unknown_speaker_and_missing_date_pause_then_resume_once():
    text = "[00:18] Ana: Hi.\n[00:24] Speaker 7: I'll send the report tomorrow."
    events = offline(note(text))
    assert len(events) == 1 and events[0]["type"] == "clarify"
    assert "tomorrow" in events[0]["excerpt"]
    for day, due in [("2027-01-04", "2027-01-05"), ("2026-12-25", "2026-12-26")]:
        events = offline(note(text, "confirmed", day))
        assert not any(event["type"] == "clarify" for event in events)
        draft = events[-1]["draft"]
        task = draft["tasks"][0]
        assert task["date"] == due
        assert (
            not task["owner"]
            and [q["field"] for q in task["ask"]] == ["owner"]
            and draft["people"] == ["Ana"]
        )


def test_date_conflicts_and_explicit_choice():
    assert anchor(note(ROLLOUT, "selected"))[1]["dates"] == ["2027-01-04"]
    request = note(ROLLOUT, "confirmed")
    assert anchor(request) == (request, None)
    matched = note(ROLLOUT, "selected", "2027-01-04")
    assert anchor(matched) == (matched, None)
    dates = anchor(
        note(
            "Meeting date: 2027-01-04\nDate: January 6, 2027\nAna: I'll follow up tomorrow."
        )
    )[1]
    assert dates["dates"] == ["2027-01-04", "2027-01-06"]


@pytest.mark.parametrize(
    "text",
    [
        "Call Jo tomorrow.",
        "Call Jo on 8 January 2027.",
        "Notes: We decided to launch on 15 February 2027.",
        "Meeting notes\n[00:14] Jo: I'll send the files by 29 January 2027.",
        "Meeting notes\n[00:14] Jo: I'll send the files.",
        "Team meeting\nJo: Launch date locked for 15 February 2027.",
    ],
)
def test_no_unnecessary_question_or_milestone_anchor(text):
    request = note(text)
    assert anchor(request) == (request, None)


@pytest.mark.parametrize(
    "phrase,expected",
    [
        ("before Friday", "2027-01-07"),
        ("by Friday", "2027-01-08"),
        ("by tomorrow afternoon, Tuesday", "2027-01-05"),
        ("tomorrow morning, Wednesday", ""),
        ("January 29", "2027-01-29"),
        ("by 29 January", "2027-01-29"),
        ("by 3 Jan", "2028-01-03"),
        ("January 32", ""),
    ],
)
def test_calendar_phrases(phrase, expected):
    assert resolve_due(phrase, "Send the file " + phrase, date(2027, 1, 4), None) == (
        expected,
        None,
    )


def test_no_calendar_word_as_owner_and_no_transfer_from_another_turn():
    assert not actor_in("Email the client by Friday to confirm arrival.")
    q = "put me down to send the invoice by Friday"
    text = f"[0:14] Lin: Send it to Jo.\n[01:03:12] Pat Dean: Sure, {q}."
    task = Action(
        title="Pat Dean to send the invoice by Friday",
        excerpt=q,
        owner=None,
        due="by Friday",
    )
    item = verified(
        Extraction(title="Team", summary="Work", tasks=[task]),
        note(text, "confirmed", "2027-01-04"),
    )["tasks"][0]
    assert (
        item["owner"] == "Pat Dean"
        and item["title"] == "Send the invoice"
        and item["timestamp"] == "01:03:12"
    )


def test_open_work_survives_unrelated_cancellation_only():
    req = "Someone needs to update the safety manual."
    assert len(open_requests(req + " Cancel the supplier lunch.", [])) == 1
    assert not open_requests(req + " Cancel the manual update.", [])
    assert not open_requests(req + " Ignore that.", [])
    assert not open_requests("Maybe someone needs to update the manual.", [])
    assert not open_requests(req, open_requests(req, []))
