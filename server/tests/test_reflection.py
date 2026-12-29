"""Rereads, questions and answers, tested with a scripted model and two synthetic transcripts.

oryx.txt contains changed deadlines and work without an owner. The decisions of the model must
reach the review unchanged. khanya.txt contains the invalid date "Tuesday, 14 January", which has
to lead to a question. The day of the meeting has its own tests in test_meeting_day.py.
"""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from ..main import app
from ..mira import agent
from ..mira.agent import DEFAULT_MODEL, analyse, resume
from ..mira.extraction import Extraction, NoteInput, Reply, verified
from ..mira.reference import anchor
from .test_agent import Stream

ORYX, KHANYA = (
    (Path(__file__).parents[2] / "tests" / name).read_text(encoding="utf-8").strip()
    for name in ("oryx.txt", "khanya.txt")
)
AGREED = "Let's relax that deadline: finish the production schema migration runbook by Friday afternoon instead of Wednesday."
VOLUNTEERED = "Yeah, put me down to finish the production schema migration runbook by Wednesday afternoon."


def task(title, owner, due, date, excerpt, **extra):
    return {
        "title": title,
        "owner": owner,
        "due": due,
        "date": date,
        "excerpt": excerpt,
        **extra,
    }


RUNBOOK = task(
    "Finish the production schema migration runbook",
    "Devin",
    "by Friday afternoon",
    "2027-01-08",
    AGREED,
)
STALE = task(
    RUNBOOK["title"], "Devin", "by Wednesday afternoon", "2027-01-06", VOLUNTEERED
)
FOUND = [
    task(
        "Run the read-replica failover test",
        "Marcus",
        "on 15 January",
        "2027-01-15",
        "I'll run the read-replica failover test on 15 January.",
    ),
    task(
        "Implement exponential backoff logic for the webhook retry worker",
        "Priya",
        "by Friday before 16:00",
        "2027-01-08",
        "I'll have the exponential backoff logic implemented and pushed to staging by Friday before 16:00.",
        time="15:59",
    ),
    task(
        "Submit the OAuth production key-rotation PR",
        "Kabelo",
        "tomorrow morning before 10:30",
        "2027-01-06",
        "I'll submit the OAuth production key-rotation PR tomorrow morning before 10:30.",
        time="10:29",
    ),
    task(
        "Send the updated API endpoint inventory to CyberShield",
        None,
        "sometime next week",
        None,
        "Someone needs to send them the updated API endpoint inventory",
    ),
    task(
        "Draft the POPIA data-retention addendum and email it to legal",
        "Naledi",
        "by Thursday, 7 January",
        "2027-01-07",
        "I'll draft the POPIA data-retention addendum and email it to legal by Thursday, 7 January.",
    ),
    RUNBOOK,
]
DECIDED = [
    ("Marcus", "2027-01-15", None),
    ("Priya", "2027-01-08", "15:59"),
    ("Kabelo", "2027-01-06", "10:29"),
    ("", "", None),
    ("Naledi", "2027-01-07", None),
    ("Devin", "2027-01-08", None),
]
NOTHING = {"revisions": [], "missed": [], "highlights": []}
SMALL = "Ana: The demo is on Tuesday, 14 January. Sam, you present?\nSam: Yes, I'll present the demo then."
ASK = {
    "field": "deadline",
    "question": "Is the demo on Tuesday 12 or Thursday 14 January?",
    "why": "14 January 2027 is a Thursday.",
    "options": ["2027-01-12", "2027-01-14"],
}
DEMO = task(
    "Present the demo",
    "Sam",
    "Tuesday, 14 January",
    None,
    "Yes, I'll present the demo then.",
    ask=ASK,
)


def meeting(text=ORYX, day="2027-01-05", reference="confirmed"):
    return NoteInput(text=text, date=day, reference=reference)


def draft(*tasks, **extra):
    return {"title": "Kickoff", "summary": "Plans.", "tasks": list(tasks), **extra}


def work(what, ended):
    return {"what": what, "last_word": "It is up to you.", "ended": ended}


def edit(index, replacement):
    return {**NOTHING, "revisions": [{"index": index, "replacement": replacement}]}


class Model:
    """Returns scripted answers and records the requests."""

    def __init__(self, *turns):
        self.turns = list(turns)
        self.requests, self.schemas = [], []
        self.aio = SimpleNamespace(interactions=self)

    async def create(self, **request):
        assert request["store"] is False
        self.requests.append(json.loads(request["input"]))
        self.schemas.append(request["response_format"]["schema"]["properties"])
        turn = self.turns.pop(0)
        if isinstance(turn, Exception):
            raise turn
        return turn if isinstance(turn, Stream) else Stream(json.dumps(turn))


def collect(steps):
    async def run():
        return [event async for event in steps]

    return asyncio.run(run())


def organise(model, note):
    return collect(analyse(model, DEFAULT_MODEL, note))


def outcome(events):
    return [
        (t["owner"], t["date"], t.get("time")) for t in events[-1]["draft"]["tasks"]
    ]


def test_every_decision_reaches_the_reviewer_unchanged():
    events = organise(Model(draft(*FOUND), NOTHING), meeting())
    assert outcome(events) == DECIDED
    result = events[-1]["draft"]
    assert "unchecked" not in result and not any("ask" in t for t in result["tasks"])
    assert [t["check"] for t in result["tasks"] if t["check"]] == [
        "“sometime next week” has no exact date."
    ]


@pytest.mark.parametrize(
    "due, date, time",
    [
        ("vrydag", "2027-01-08", None),
        ("two days before the farewell", "2027-01-20", None),
        ("COB Thurs", "2027-01-07", "17:00"),
        ("7/1", "2027-01-07", None),
        # The model's decision is kept even if the calendar count differs.
        ("by Friday", "2027-01-15", None),
    ],
)
def test_the_model_resolves_unusual_wording(due, date, time):
    quote = f"I'll print the banner {due}."
    print_it = task("Print the banner", "Bo", due, date, quote, time=time)
    note = meeting(f"Ana: Morning.\nBo: {quote}")
    model = Model(draft(print_it), NOTHING)
    events = organise(model, note)
    assert outcome(events) == [("Bo", date, time)]
    differs = due == "by Friday"
    assert bool(model.requests[1]["things_to_check"]) == differs
    assert bool(events[-1]["draft"]["tasks"][0]["check"]) == differs


def test_a_missing_deadline_stays_empty():
    text = "Ana: Hi.\nBo: I'll make the poster by tonight.\nAna: No rush on the poster."
    poster = task(
        "Make the poster", "Bo", None, None, "I'll make the poster by tonight."
    )
    assert outcome(organise(Model(draft(poster), NOTHING), meeting(text))) == [
        ("Bo", "", None)
    ]


def test_it_rereads_until_nothing_changes():
    thought = {"question": "Did Devin's deadline move?", "answer": "Yes, to Friday."}
    model = Model(
        {"reflection": [thought], **draft(STALE)},
        {"reflection": [thought], **edit(0, RUNBOOK)},
        {"reflection": [thought], **NOTHING},
    )
    events = organise(model, meeting())
    assert len(model.requests) == 3
    assert [e["type"] for e in events].count("thinking") == 3
    weeks = model.requests[0]["calendar"]
    assert "2027-01 Mon 4 Tue 5 Wed 6 Thu 7 Fri 8 Sat 9 Sun 10" in weeks
    assert "2026-12 Mon 28 Tue 29 Wed 30 Thu 31 2027-01 Fri 1 Sat 2 Sun 3" in weeks
    assert model.requests[1]["draft"][0]["date"] == "2027-01-06"
    assert model.requests[2]["draft"][0]["date"] == "2027-01-08"
    assert outcome(events) == [("Devin", "2027-01-08", None)]
    # Only the first reread returns key points.
    assert ["insights" in fields for fields in model.schemas] == [False, True, False]
    # A reworded title is not a changed decision, so there is no third call.
    same = Model(draft(RUNBOOK), edit(0, {**RUNBOOK, "title": "Finish the runbook"}))
    assert outcome(organise(same, meeting())) == [("Devin", "2027-01-08", None)]
    assert len(same.requests) == 2


def test_a_new_question_is_checked_before_it_is_asked():
    unsure = {**RUNBOOK, "ask": {**ASK, "question": "Wednesday or Friday?"}}
    model = Model(draft(RUNBOOK), edit(0, unsure), edit(0, RUNBOOK), NOTHING)
    events = organise(model, meeting())
    assert len(model.requests) == 4
    assert "ask" not in events[-1]["draft"]["tasks"][0]


def test_open_work_without_a_task_is_reported_once():
    inventory = FOUND[3]
    listed = [
        work("Finish the schema migration runbook", "taken"),
        work("Send CyberShield the API endpoint inventory", "open"),
        work("Clean up the orphaned invoice rows", "done"),
        work("Migrate the SOAP endpoints to GraphQL", "dropped"),
        work("Call the vendor if the drill fails", "idea"),
        work("Keep the REST wrappers as they are", "decision"),
    ]
    model = Model(
        draft(RUNBOOK, work=listed), {**NOTHING, "missed": [inventory]}, NOTHING
    )
    events = organise(model, meeting())
    first, second = model.requests[1:]
    assert first["open_work"] == [item["what"] for item in listed[:2]]
    [gap] = [p for p in first["things_to_check"] if p["index"] == "open_work"]
    assert "cover: Send CyberShield the API endpoint inventory." in gap["problem"]
    # The first reread decides about it.
    assert not any(p["index"] == "open_work" for p in second["things_to_check"])
    assert [t[0] for t in outcome(events)] == ["", "Devin"]
    # The progress display counts the work while it is being listed.
    found = [e["found"] for e in events if e["type"] == "reading" and "found" in e]
    assert found == sorted(found) and found[-1] == len(listed)
    # Nothing is reported if every piece of open work has a task.
    model = Model(draft(RUNBOOK, work=listed[:1] + listed[2:]), NOTHING)
    organise(model, meeting())
    assert not model.requests[1]["things_to_check"]


def test_removed_tasks_are_reported_to_the_next_reread():
    model = Model(draft(*FOUND), edit(0, None), {**NOTHING, "missed": [FOUND[0]]}, NOTHING)  # fmt: skip
    events = organise(model, meeting())
    told = [p["problem"] for p in model.requests[2]["things_to_check"]]
    assert any(f'You dropped "{FOUND[0]["title"]}"' in problem for problem in told)
    assert sorted(outcome(events)) == sorted(DECIDED)


def test_a_long_title_is_shortened():
    events = organise(Model({**draft(*FOUND), "title": "Kickoff " * 40}, NOTHING), meeting())  # fmt: skip
    assert len(events[-1]["draft"]["title"]) <= 120 and outcome(events) == DECIDED
    assert not any(e["type"] == "retry" for e in events)


@pytest.mark.parametrize("word", ["null", " NULL. ", "None", "n/a", "", None])
def test_the_word_null_never_replaces_the_summary(word):
    first = draft(*FOUND, summary="The team fixed every deadline.")
    events = organise(Model(first, {**NOTHING, "summary": word}), meeting())
    assert events[-1]["draft"]["summary"] == "The team fixed every deadline."
    assert outcome(events) == DECIDED


def test_the_word_null_is_not_an_owner_or_a_reason():
    unowned = {**FOUND[3], "owner": "null", "due": "None", "date": "null", "why": "null"}  # fmt: skip
    events = organise(Model(draft(unowned), {**NOTHING, "project": "null"}), meeting())
    assert outcome(events) == [("", "", None)]
    assert "why" not in events[-1]["draft"]["tasks"][0]


def test_a_missing_summary_is_written_by_the_reread_or_taken_from_the_key_points():
    blank = draft(RUNBOOK, summary="null")
    model = Model(blank, {**NOTHING, "summary": "Devin has until Friday."})
    events = organise(model, meeting())
    told = [p["problem"] for p in model.requests[1]["things_to_check"]]
    assert any("summary is empty" in problem for problem in told)
    assert events[-1]["draft"]["summary"] == "Devin has until Friday."
    # Progress events don't contain an empty summary either.
    assert not any(e.get("summary") == "null" for e in events)
    point = {"kind": "Decision", "text": "The runbook moved to Friday.", "excerpt": AGREED}  # fmt: skip
    events = organise(Model(blank, {**NOTHING, "insights": [point]}), meeting())
    assert events[-1]["draft"]["summary"] == "The runbook moved to Friday."
    # If the reread fails as well, the title is used. The answer is not rejected.
    events = organise(Model(blank, ValueError("offline")), meeting())
    assert events[-1]["draft"]["summary"] == "Kickoff"
    assert not any(e["type"] == "retry" for e in events)


def test_a_long_key_point_ends_on_a_whole_word():
    text = "The cloud budget is capped and any new cluster needs written approval. " * 6
    point = {"kind": "Priority", "text": text, "excerpt": AGREED}
    events = organise(Model(draft(RUNBOOK), {**NOTHING, "insights": [point]}), meeting())  # fmt: skip
    [shown] = events[-1]["draft"]["insights"]
    assert len(shown["text"]) <= 300 and shown["text"].endswith("…")
    assert text.startswith(shown["text"][:-1] + " ")


GUIDE = "I'll have the merchant sandbox onboarding guide drafted and shared with support by Tuesday, 14 January."
KHANYA_TASKS = [
    task(
        "Submit the 3DS certificate rotation PR",
        "Lerato",
        "tomorrow morning before 11:00",
        "2027-01-07",
        "I'll submit the production 3DS certificate rotation PR tomorrow morning before 11:00.",
        time="10:59",
    ),
    task(
        "Email the POPIA addendum to legal",
        "Annelise",
        "by Thursday, 7 January",
        "2027-01-07",
        "I'll draft the POPIA cross-border data transfer addendum and email it to legal by Thursday, 7 January.",
    ),
    # The model resolved the contradiction without evidence.
    task(
        "Draft the onboarding guide",
        "Lerato",
        "by Tuesday, 14 January",
        "2027-01-14",
        GUIDE,
    ),
]


def khanya(*turns):
    model = Model(draft(*KHANYA_TASKS), *turns)
    return organise(model, meeting(KHANYA, "2027-01-06"))[-1]["draft"]


def corrected(result, day, *answers):
    return Reply.model_validate(
        {
            "note": meeting(KHANYA, day).model_dump(mode="json"),
            "state": result["state"],
            "answers": answers,
        }
    )


def test_only_the_contradicting_date_is_asked():
    result = khanya(NOTHING)
    assert ["ask" in t for t in result["tasks"]] == [False, False, True]
    assert result["tasks"][2]["ask"][0]["options"] == ["2027-01-14", "2027-01-12"]


def test_a_corrected_day_moves_relative_deadlines():
    result = khanya(NOTHING)
    model = Model(edit(0, {**KHANYA_TASKS[0], "date": "2027-01-06"}), NOTHING)
    events = collect(resume(model, DEFAULT_MODEL, corrected(result, "2027-01-05")))
    told = model.requests[0]
    assert told["human_answers"][0]["answer"] == "No, it was on Tuesday 5 January 2027."
    # Only the relative deadline is reported.
    problems = [p["index"] for p in told["things_to_check"]]
    assert 0 in problems and 1 not in problems
    assert [t[1] for t in outcome(events)] == ["2027-01-06", "2027-01-07", "2027-01-14"]
    final = events[-1]["draft"]
    assert final["referenceDate"] == "2027-01-05"
    # The same applies without a model. If the day stays the same, nothing is requested.
    for day, first in [("2027-01-05", "2027-01-06"), ("2027-01-06", "2027-01-07")]:
        events = collect(resume(None, DEFAULT_MODEL, corrected(result, day)))
        assert [t[1] for t in outcome(events)] == [first, "2027-01-07", "2027-01-14"]
    unused = Model()
    collect(resume(unused, DEFAULT_MODEL, corrected(result, "2027-01-06")))
    assert not unused.requests


@pytest.mark.parametrize(
    "due, named, options",
    [
        ("by Tuesday, 14 January", None, ["2027-01-14", "2027-01-12"]),
        # The model returns the weekday and the date, which are then compared.
        ("teen Vry 14/1", ("Friday", "2027-01-14"), ["2027-01-14", "2027-01-15"]),
        ("by Thurs 14/1", ("Thursday", "2027-01-14"), None),
    ],
)
def test_a_contradiction_needs_proof_or_a_question(due, named, options):
    text = f"Ana: I'll send the guide {due}.\nBo: The board meets on the 13th, so the guide is due the day after."
    named = named and {"weekday": named[0], "date": named[1], "proof": None}
    guide = task(
        "Send the guide",
        "Ana",
        due,
        "2027-01-14",
        f"I'll send the guide {due}.",
        named=named,
    )
    model = Model(draft(guide), NOTHING)
    item = organise(model, meeting(text))[-1]["draft"]["tasks"][0]
    assert item["date"] == "2027-01-14"
    assert [a["options"] for a in item.get("ask", [])] == ([options] if options else [])
    problems = " ".join(p["problem"] for p in model.requests[1]["things_to_check"])
    assert ("contradicts itself" in problems) == bool(options)
    if not options:
        return
    # Separate evidence settles it. A quote of the contradiction does not.
    for proof, asks in [("the guide is due the day after", False), (due, True)]:
        weekday = named["weekday"] if named else "Tuesday"
        guide["named"] = {"weekday": weekday, "date": "2027-01-14", "proof": proof}
        item = organise(Model(draft(guide), NOTHING), meeting(text))[-1]["draft"][
            "tasks"
        ][0]
        assert ("ask" in item) == asks and item["check"]


def test_key_points_are_not_repeated():
    point = {
        "kind": "Decision",
        "text": "No Rust rewrite.",
        "excerpt": "Hard no on the Rust rewrite.",
    }
    quotes = ["We explicitly rejected rewriting the ISO-8583 adapter"]
    for insights, highlights in [([point], []), ([], quotes)]:
        audit = {**NOTHING, "insights": insights, "highlights": quotes}
        result = khanya(audit)
        assert result.get("insights", []) == insights
        assert result["highlights"] == highlights


def test_inconsistencies_are_reported_and_the_task_is_kept():
    wrong = task("Order the cake", "Zanele", "by Friday", "soon", "Zanele orders cake")
    model = Model(draft(wrong), NOTHING)
    events = organise(model, meeting(SMALL))
    told = " ".join(p["problem"] for p in model.requests[1]["things_to_check"])
    for part in ("word for word", "not named", "not a real", "2027-01-08"):
        assert part in told
    item = events[-1]["draft"]["tasks"][0]
    assert item["title"] == "Order the cake" and item["excerpt"] == ""
    assert "couldn’t quote" in item["check"]


@pytest.mark.parametrize("failure", [TimeoutError(), {"revisions": "broken"}])
def test_a_failed_reread_keeps_the_models_draft(failure):
    events = organise(Model(draft(*FOUND), failure), meeting())
    assert events[-1]["draft"].get("mode") != "extractive"
    assert outcome(events) == DECIDED
    # The draft is marked as unchecked for the reviewer.
    assert events[-1]["draft"]["unchecked"]


class Overloaded(Exception):
    status_code = 503


class Cut(Stream):
    """A stream that ends with an error."""

    async def __aiter__(self):
        async for event in super().__aiter__():
            if event.event_type == "interaction.completed":
                yield SimpleNamespace(
                    event_type="error", error=SimpleNamespace(code="overloaded")
                )
                return
            yield event


@pytest.mark.parametrize("failure", [Overloaded(), Cut('{"reflection": [')])
def test_a_temporary_failure_is_retried(failure, monkeypatch, caplog):
    monkeypatch.setattr(agent, "PAUSE", 0)
    model = Model(failure, draft(*FOUND), NOTHING)
    events = organise(model, meeting())
    assert [e["type"] for e in events].count("retry") == 1
    assert events[-1]["draft"].get("mode") != "extractive"
    assert outcome(events) == DECIDED
    # The cause is logged without note text.
    assert "503" in caplog.text or "overloaded" in caplog.text
    assert "Priya" not in caplog.text


def test_an_outage_leads_to_an_extractive_draft(monkeypatch):
    monkeypatch.setattr(agent, "PAUSE", 0)
    events = organise(Model(Overloaded(), Overloaded()), meeting())
    assert events[-1]["draft"]["mode"] == "extractive"


def test_a_late_failure_is_not_retried_without_time(monkeypatch):
    monkeypatch.setattr(agent, "SECOND_CHANCE", agent.BUDGET)
    model = Model(Overloaded(), draft(*FOUND), NOTHING)
    assert organise(model, meeting())[-1]["draft"]["mode"] == "extractive"
    assert len(model.requests) == 1


def paused():
    events = organise(Model(draft(DEMO), NOTHING), meeting(SMALL))
    result = events[-1]["draft"]
    assert result["tasks"][0]["ask"] == [ASK]
    return result


def reply(result, answer, field="deadline", text=SMALL, **extra):
    return Reply.model_validate(
        {
            "note": meeting(text).model_dump(mode="json"),
            "state": result["state"],
            "answers": [
                {
                    "task": 0,
                    "field": field,
                    "question": "Which day?",
                    "answer": answer,
                }
            ],
            **extra,
        }
    )


def test_the_reviewers_answer_takes_priority():
    # The model returns a wrong date and then removes the task. The answer is kept both times.
    model = Model(
        {
            **edit(0, {**DEMO, "date": "2027-01-14", "ask": None}),
            "summary": "Sam presents on Tuesday 12 January.",
        },
        edit(0, None),
    )
    events = collect(resume(model, DEFAULT_MODEL, reply(paused(), "2027-01-12")))
    asked = model.requests[0]["human_answers"][0]
    assert asked["answer"] == "2027-01-12" and asked["about"] == "Present the demo"
    assert events[0]["type"] == "applying"
    assert outcome(events) == [("Sam", "2027-01-12", None)]
    final = events[-1]["draft"]
    assert "12 January" in final["summary"]
    assert not final["tasks"][0]["check"] and "ask" not in final["tasks"][0]


@pytest.mark.parametrize("client", [None, "down"])
def test_answers_are_kept_without_a_model(client):
    model = Model(TimeoutError()) if client else None
    events = collect(resume(model, DEFAULT_MODEL, reply(paused(), "2027-01-12")))
    assert outcome(events) == [("Sam", "2027-01-12", None)]
    # A skipped question needs no model call, stays visible and is not repeated.
    unused = Model()
    events = collect(resume(unused, DEFAULT_MODEL, reply(paused(), "")))
    item = events[-1]["draft"]["tasks"][0]
    assert not item["date"] and item["check"] and "ask" not in item
    assert not unused.requests


def test_a_text_answer_can_introduce_a_new_person():
    ask = {**ASK, "field": "detail", "question": "Is Sam still free?", "options": []}
    result = organise(Model(draft({**DEMO, "ask": ask}), NOTHING), meeting(SMALL))[-1]
    moved = {**DEMO, "owner": "Zoe", "date": "2027-01-12", "ask": None}
    model = Model(edit(0, moved), NOTHING)
    request = reply(result["draft"], "No, Zoe takes it on Tuesday", "detail")
    events = collect(resume(model, DEFAULT_MODEL, request))
    assert outcome(events) == [("Zoe", "2027-01-12", None)]
    assert "name isn’t" not in events[-1]["draft"]["tasks"][0]["check"]


def test_follow_up_questions_stop_after_the_second_round():
    again = {**DEMO, "ask": {**ASK, "field": "detail", "question": "Which room?"}}
    for number, asks in [(1, True), (2, False)]:
        model = Model(edit(0, again), NOTHING)
        request = reply(paused(), "2027-01-12", round=number)
        final = collect(resume(model, DEFAULT_MODEL, request))[-1]["draft"]
        assert ("ask" in final["tasks"][0]) == asks


def test_resume_endpoint(monkeypatch):
    for key in (
        "GEMINI_API_KEY",
        "MIRA_INTERNAL_KEY",
        "FIRESTORE_PROJECT_ID",
        "GOOGLE_APPLICATION_CREDENTIALS",
        "FIRESTORE_EMULATOR_HOST",
    ):
        monkeypatch.delenv(key, raising=False)
    body = reply(paused(), "2027-01-12").model_dump(mode="json")
    with TestClient(app) as client:
        response = client.post("/organise/resume", json=body)
        assert response.headers["content-type"].startswith("application/x-ndjson")
        last = json.loads(response.text.splitlines()[-1])
        assert last["draft"]["tasks"][0]["date"] == "2027-01-12"
        body["answers"][0]["task"] = 5
        assert client.post("/organise/resume", json=body).status_code == 422


def test_rules_keep_unrelated_deadlines():
    """A change of plan only affects the task it belongs to."""
    tasks = [{**t, "date": None, "time": None} for t in [*FOUND[:5], STALE]]
    result = verified(Extraction.model_validate(draft(*tasks)), meeting())["tasks"]
    assert [(t["owner"], t["date"], t.get("time")) for t in result][:5] == DECIDED[:5]
    moved = verified(Extraction.model_validate(draft(STALE)), meeting())["tasks"][0]
    assert not moved["date"] and moved["ask"][0]["options"] == ["2027-01-06"]
    assert "instead of Wednesday" in moved["ask"][0]["why"]


@pytest.mark.parametrize("reference", ["auto", "selected"])
def test_rules_question_an_impossible_meeting_date(reference):
    _, pause = anchor(meeting(day="2026-12-26", reference=reference))
    assert pause["dates"][0] == "2027-01-04" and len(pause["excerpt"]) <= 240
    assert "next week Friday, 15 January" in pause["reason"]
    confirmed = meeting(day="2026-12-26")
    assert anchor(confirmed) == (confirmed, None)
