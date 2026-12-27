"""Self-questioning and the pause for a human, with a scripted model and no credentials.

The Oryx transcript is the meeting whose export lost three deadlines and one owner even
though the model had found them. These tests keep the rules from doing that again.
"""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from .main import app
from .mira.agent import DEFAULT_MODEL, analyse, resume
from .mira.extraction import Action, Extraction, NoteInput, Reply, examine, verified
from .mira.reference import anchor
from .test_agent import Stream

ORYX = (
    (Path(__file__).parents[1] / "tests" / "oryx.txt")
    .read_text(encoding="utf-8")
    .strip()
)
AGREED = "Let's relax that deadline: finish the production schema migration runbook by Friday afternoon instead of Wednesday."
VOLUNTEERED = "Yeah, put me down to finish the production schema migration runbook by Wednesday afternoon."
RUNBOOK = {
    "title": "Finish the production schema migration runbook",
    "owner": "Devin",
    "due": "by Friday afternoon",
    "date": "2027-01-08",
    "excerpt": AGREED,
    "support": [VOLUNTEERED],
}
FOUND = [
    {
        "title": "Run the read-replica failover test",
        "owner": "Marcus",
        "due": "on 15 January",
        "excerpt": "I'll run the read-replica failover test on 15 January.",
    },
    {
        "title": "Implement exponential backoff logic for the webhook retry worker",
        "owner": "Priya",
        "due": "by Friday before 16:00",
        "excerpt": "I'll have the exponential backoff logic implemented and pushed to staging by Friday before 16:00.",
    },
    {
        "title": "Submit the OAuth production key-rotation PR",
        "owner": "Kabelo",
        "due": "tomorrow morning before 10:30",
        "excerpt": "I'll submit the OAuth production key-rotation PR tomorrow morning before 10:30.",
    },
    {
        "title": "Send the updated API endpoint inventory to CyberShield",
        "owner": None,
        "due": None,
        "excerpt": "Someone needs to send them the updated API endpoint inventory",
    },
    {
        "title": "Draft the POPIA data-retention addendum and email it to legal",
        "owner": "Naledi",
        "due": "by Thursday, 7 January",
        "excerpt": "I'll draft the POPIA data-retention addendum and email it to legal by Thursday, 7 January.",
    },
    RUNBOOK,
]
NOTHING = {"revisions": [], "missed": [], "highlights": []}
SMALL = "Ana: We need the banner.\nBo: I'll print the banner by Thursday, 8 January."
PRINT = {
    "title": "Print the banner",
    "owner": "Bo",
    "due": "by Thursday, 8 January",
    "excerpt": "I'll print the banner by Thursday, 8 January.",
}


def meeting(text=ORYX, day="2027-01-04", reference="confirmed"):
    return NoteInput(text=text, date=day, reference=reference)


def draft(*tasks, **extra):
    return {"title": "Kickoff", "summary": "Plans.", "tasks": list(tasks), **extra}


class Model:
    """Replays scripted turns and records what it was asked."""

    def __init__(self, *turns):
        self.turns = list(turns)
        self.requests = []
        self.aio = SimpleNamespace(interactions=self)

    async def create(self, **request):
        assert request["store"] is False
        self.requests.append(request | {"input": json.loads(request["input"])})
        turn = self.turns.pop(0)
        if isinstance(turn, Exception):
            raise turn
        return Stream(json.dumps(turn))


def collect(steps):
    async def run():
        return [event async for event in steps]

    return asyncio.run(run())


def organise(model, note):
    return collect(analyse(model, DEFAULT_MODEL, note))


@pytest.mark.parametrize(
    "day, tomorrow, friday",
    [
        ("2027-01-04", "2027-01-05", "2027-01-08"),
        ("2026-12-26", "2026-12-27", "2027-01-01"),
    ],
)
def test_rules_keep_every_owner_and_deadline_the_model_found(day, tomorrow, friday):
    tasks = [{**task, "date": None} for task in FOUND]
    result = verified(Extraction.model_validate(draft(*tasks)), meeting(day=day))
    assert [(t["owner"], t["date"], t.get("time")) for t in result["tasks"]] == [
        ("Marcus", "2027-01-15", None),
        ("Priya", friday, "15:59"),
        ("Kabelo", tomorrow, "10:29"),
        ("", "", None),
        ("Naledi", "2027-01-07", None),
        ("Devin", friday, None),
    ]
    assert not any(t["check"] or t.get("ask") for t in result["tasks"])


def test_a_changed_plan_only_challenges_the_task_it_describes():
    stale = {
        **RUNBOOK,
        "excerpt": VOLUNTEERED,
        "due": "by Wednesday afternoon",
        "date": "2027-01-06",
        "support": [],
    }
    found = examine(Extraction.model_validate(draft(*FOUND[:5], stale)), meeting())
    assert [p["index"] for p in found.problems] == [5]
    assert "Friday afternoon instead of Wednesday" in found.problems[0]["problem"]
    question = found.tasks[5]["ask"][0]
    assert question["field"] == "deadline" and question["options"] == ["2027-01-06"]


def test_a_dropped_claim_always_becomes_a_question():
    """An owner or date the rules reject must never just disappear."""
    unproven = {**RUNBOOK, "support": []}
    item = examine(Extraction.model_validate(draft(unproven)), meeting()).tasks[0]
    assert not item["owner"] and item["ask"][0]["options"] == ["Devin"]
    # 8 January 2027 is a Friday.
    item = examine(Extraction.model_validate(draft(PRINT)), meeting(SMALL)).tasks[0]
    assert not item["date"] and item["ask"][0]["options"] == [
        "2027-01-08",
        "2027-01-07",
    ]


def test_model_and_calendar_must_agree():
    def check(due, day):
        text = f"Ana: Hello.\nBo: I'll print the banner {due}."
        task = {**PRINT, "due": due, "date": day, "excerpt": text.split("Bo: ")[1]}
        found = examine(Extraction.model_validate(draft(task)), meeting(text))
        return found.tasks[0]["date"], found.tasks[0].get("ask"), found.problems

    assert check("by Friday", "2027-01-08") == ("2027-01-08", None, [])
    assert check("before Friday", "2027-01-08") == ("2027-01-07", None, [])
    day, ask, problems = check("by Friday", "2027-01-15")
    assert ask[0]["options"] == ["2027-01-08", "2027-01-15"] and problems
    # The model may read wording the calendar rules don't know, but not invent a day.
    day, ask, problems = check("by the end of January", "2027-01-31")
    assert day == "2027-01-31" and not ask and problems[0]["soft"]
    assert check("next week", "2027-01-15")[:2] == ("", None)


@pytest.mark.parametrize("reference", ["auto", "selected"])
def test_a_meeting_date_the_transcript_rules_out_is_questioned_once(reference):
    _, pause = anchor(meeting(day="2026-12-26", reference=reference))
    assert pause["type"] == "clarify" and pause["dates"][0] == "2027-01-04"
    assert "next week Friday, 15 January" in pause["reason"]
    assert "next week Friday, 15 January" in pause["excerpt"]
    assert len(pause["excerpt"]) <= 240
    for day, choice in [("2027-01-05", reference), ("2026-12-26", "confirmed")]:
        note = meeting(day=day, reference=choice)
        if (day, choice) != ("2027-01-05", "auto"):
            assert anchor(note) == (note, None)


def test_model_can_dispute_the_meeting_date_only_with_a_quote():
    text = "Ana: Happy new year all.\nBo: I'll print the banner tomorrow."
    claim = {"date": "2027-01-04", "quote": "Happy new year all."}
    note = meeting(text, "2026-12-26", "selected")
    events = organise(Model(draft(meeting_day=claim)), note)
    assert events[-1]["type"] == "clarify" and events[-1]["dates"] == ["2027-01-04"]
    for proof, choice in [("invented", "selected"), (claim["quote"], "confirmed")]:
        model = Model(draft(meeting_day={**claim, "quote": proof}), NOTHING)
        events = organise(model, note.model_copy(update={"reference": choice}))
        assert events[-1]["type"] == "result"


def test_the_model_answers_the_checker_before_a_human_is_asked():
    thought = {
        "question": "Did Devin's deadline move?",
        "answer": "Yes, to Friday 8 January.",
    }
    stale = {
        **RUNBOOK,
        "excerpt": VOLUNTEERED,
        "due": "by Wednesday afternoon",
        "date": "2027-01-06",
        "support": [],
    }
    fix = {**NOTHING, "revisions": [{"index": 0, "replacement": RUNBOOK}]}
    model = Model(
        {"reflection": [thought], **draft(stale)}, {"reflection": [thought], **fix}
    )
    events = organise(model, meeting())
    assert [e["type"] for e in events if e["type"] == "thinking"] == ["thinking"] * 2
    first, second = model.requests
    assert "Mon 2027-01-04" in first["input"]["reference"]["calendar"]
    assert "instead of Wednesday" in second["input"]["objections"][0]["problem"]
    assert second["input"]["possible_misses"]
    task = events[-1]["draft"]["tasks"][0]
    assert (task["owner"], task["date"]) == ("Devin", "2027-01-08")
    assert "ask" not in task and "state" not in events[-1]["draft"]


@pytest.mark.parametrize("failure", [TimeoutError(), {"revisions": "broken"}])
def test_a_failed_reflection_keeps_the_first_draft(failure):
    events = organise(Model(draft(*FOUND), failure), meeting())
    result = events[-1]["draft"]
    assert result.get("mode") != "extractive"
    assert {"Devin", "Kabelo", "Marcus", "Naledi", "Priya"} <= {
        t["owner"] for t in result["tasks"]
    }


def paused():
    """The weekday and date conflict, and two looks at the note cannot settle it."""
    model = Model(draft(PRINT), NOTHING, NOTHING)
    events = organise(model, meeting(SMALL))
    assert len(model.requests) == 3 and any(e["type"] == "resolving" for e in events)
    result = events[-1]["draft"]
    question = result["tasks"][0]["ask"][0]
    assert question["options"] == ["2027-01-08", "2027-01-07"]
    return result, question


def reply(result, question, answer, **extra):
    return Reply.model_validate(
        {
            "note": meeting(SMALL).model_dump(mode="json"),
            "state": result["state"],
            "answers": [
                {
                    "task": 0,
                    "field": question["field"],
                    "question": question["question"],
                    "answer": answer,
                }
            ],
            **extra,
        }
    )


def test_the_human_answer_returns_to_the_model_and_wins():
    result, question = paused()
    # The model uses the answer elsewhere, but tries to keep its own date.
    stubborn = {**PRINT, "due": "by Thursday, 8 January", "date": "2027-01-08"}
    model = Model(
        {
            **NOTHING,
            "summary": "Bo prints the banner by Thursday 7 January.",
            "revisions": [{"index": 0, "replacement": stubborn}],
        }
    )
    events = collect(
        resume(model, DEFAULT_MODEL, reply(result, question, "2027-01-07"))
    )
    asked = model.requests[0]["input"]["human_answers"][0]
    assert asked["answer"] == "2027-01-07" and asked["about"] == "Print the banner"
    assert events[0]["type"] == "applying"
    final = events[-1]["draft"]
    assert final["tasks"][0]["date"] == "2027-01-07"
    assert not final["tasks"][0]["check"] and "ask" not in final["tasks"][0]
    assert "7 January" in final["summary"]


@pytest.mark.parametrize("model", [None, "down"])
def test_answers_and_skips_survive_without_the_model(model):
    result, question = paused()
    client = Model(TimeoutError()) if model else None
    events = collect(
        resume(client, DEFAULT_MODEL, reply(result, question, "2027-01-07"))
    )
    assert events[-1]["draft"]["tasks"][0]["date"] == "2027-01-07"
    # A skipped question stays open for review, costs no model call and is not repeated.
    unused = Model()
    events = collect(resume(unused, DEFAULT_MODEL, reply(result, question, "")))
    task = events[-1]["draft"]["tasks"][0]
    assert not task["date"] and task["check"] and "ask" not in task
    assert not unused.requests


def test_a_free_text_answer_can_name_someone_the_note_does_not():
    text = "Ana: The banner is urgent.\nBo: Agreed."
    question = {
        "field": "detail",
        "question": "Is anyone printing the banner?",
        "why": "Nobody took it.",
        "options": [],
    }
    task = Action.model_validate(
        {
            "title": "Print the banner",
            "owner": None,
            "due": None,
            "excerpt": "The banner is urgent.",
            "ask": question,
        }
    ).model_dump()
    state = {"draft": draft(task), "audit": NOTHING}
    fixed = {**task, "owner": "Zoe", "due": "on Friday", "ask": None}
    fixed.pop("settled")
    model = Model({**NOTHING, "revisions": [{"index": 0, "replacement": fixed}]})
    request = reply({"state": state}, question, "Zoe will print it on Friday")
    request.note = meeting(text)
    events = collect(resume(model, DEFAULT_MODEL, request))
    item = events[-1]["draft"]["tasks"][0]
    assert (item["owner"], item["date"]) == ("Zoe", "2027-01-08")


def test_follow_up_questions_stop_after_the_second_round():
    result, question = paused()
    again = {
        **PRINT,
        "ask": {
            "field": "detail",
            "question": "Which printer?",
            "why": "Two were named.",
            "options": [],
        },
    }
    turn = {**NOTHING, "revisions": [{"index": 0, "replacement": again}]}
    for number, asks in [(1, True), (2, False)]:
        request = reply(result, question, "2027-01-07", round=number)
        final = collect(resume(Model(turn), DEFAULT_MODEL, request))[-1]["draft"]
        assert ("ask" in final["tasks"][0]) == asks == ("state" in final)


def test_resume_endpoint_checks_the_returned_draft(monkeypatch):
    for key in (
        "GEMINI_API_KEY",
        "MIRA_INTERNAL_KEY",
        "FIRESTORE_PROJECT_ID",
        "GOOGLE_APPLICATION_CREDENTIALS",
        "FIRESTORE_EMULATOR_HOST",
    ):
        monkeypatch.delenv(key, raising=False)
    result, question = paused()
    body = reply(result, question, "2027-01-07").model_dump(mode="json")
    with TestClient(app) as client:
        response = client.post("/organise/resume", json=body)
        assert response.headers["content-type"].startswith("application/x-ndjson")
        last = json.loads(response.text.splitlines()[-1])
        assert last["draft"]["tasks"][0]["date"] == "2027-01-07"
        forged = json.loads(json.dumps(body))
        forged["state"]["draft"]["tasks"][0]["excerpt"] = "Never said."
        assert client.post("/organise/resume", json=forged).status_code == 422
        outside = json.loads(json.dumps(body))
        outside["answers"][0]["task"] = 5
        assert client.post("/organise/resume", json=outside).status_code == 422
