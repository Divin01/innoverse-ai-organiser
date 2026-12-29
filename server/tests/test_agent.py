"""Note analysis with a scripted model, rule-based checks and the HTTP routes."""

import asyncio
import json
from datetime import date
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from ..main import app
from ..mira.agent import DEFAULT_MODEL, analyse
from ..mira.extraction import Extraction, InvalidDraft, NoteInput, verified
from ..mira.timing import deadline

DAY = "2026-12-31"
TEXT = "Amina will send the agenda to Leo tomorrow."
NOTE = NoteInput(text=TEXT, date=DAY)
TASK = {
    "title": "Send the agenda",
    "owner": "Amina",
    "due": "tomorrow",
    "date": "2027-01-01",
    "excerpt": TEXT,
}
DRAFT = {"title": "Meeting prep", "summary": TEXT, "tasks": [TASK]}


@pytest.mark.parametrize(
    "phrase, expected",
    [
        ("today", DAY),
        ("Tomorrow", "2027-01-01"),
        ("by Friday", "2027-01-01"),
        ("Thursday", DAY),
        ("by 8 January 2027", "2027-01-08"),
        ("January 8th, 2027", "2027-01-08"),
        ("in three days", "2027-01-03"),
        ("2027-02-29", ""),
        ("next week", ""),
        ("3/4", ""),
        ("on 2028-02-29", "2028-02-29"),
    ],
)
def test_calendar(phrase, expected):
    assert deadline(phrase, date.fromisoformat(DAY)) == expected


def test_evidence():
    draft = Extraction.model_validate(DRAFT)
    action = verified(draft, NOTE)["tasks"][0]
    assert action["owner"] == "Amina"
    assert action["date"] == "2027-01-01"
    assert action["check"] == ""
    with pytest.raises(InvalidDraft):
        verified(draft, NoteInput(text="We met for lunch.", date=DAY))


@pytest.mark.parametrize("owner", ["Leo", "Ami", "Divin"])
def test_invented_owner_recipient_and_unsupported_deadline(owner):
    draft = Extraction.model_validate(
        {**DRAFT, "tasks": [{**TASK, "owner": owner, "due": "today"}]}
    )
    action = verified(draft, NOTE)["tasks"][0]
    # The note names one actor, who replaces the unsupported owner. The task is flagged.
    assert action["owner"] == "Amina" and action["date"] == ""
    assert "deadline" in action["check"] and "owns" in action["check"]


def test_zero_actions_and_repeats():
    assert (
        verified(Extraction.model_validate({**DRAFT, "tasks": []}), NOTE)["tasks"] == []
    )
    assert (
        len(
            verified(Extraction.model_validate({**DRAFT, "tasks": [TASK, TASK]}), NOTE)[
                "tasks"
            ]
        )
        == 1
    )


class Stream:
    def __init__(self, text):
        self.text = text

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def __aiter__(self):
        for i in range(0, len(self.text), 7):
            yield SimpleNamespace(
                event_type="step.delta",
                delta=SimpleNamespace(type="text", text=self.text[i : i + 7]),
            )
        yield SimpleNamespace(
            event_type="interaction.completed",
            interaction=SimpleNamespace(status="completed"),
        )


def collect(*results):
    outputs = iter(results)

    async def create(**kwargs):
        assert kwargs["store"] is False
        assert kwargs["response_format"]["mime_type"] == "application/json"
        item = next(outputs)
        if isinstance(item, Exception):
            raise item
        assert kwargs["stream"] is True
        return Stream(item if isinstance(item, str) else json.dumps(item))

    async def run():
        client = SimpleNamespace(
            aio=SimpleNamespace(interactions=SimpleNamespace(create=create))
        )
        return [event async for event in analyse(client, DEFAULT_MODEL, NOTE)]

    return asyncio.run(run())


def test_stream_and_correction():
    events = collect(
        '{"title":',
        json.dumps(DRAFT),
        {"revisions": [], "missed": [], "highlights": []},
    )
    assert [e["type"] for e in events] == [
        "reading",
        "reference",
        "checking",
        "retry",
        "actions",
        "actions",
        "checking",
        "reconciling",
        "result",
    ]
    assert events[-1]["draft"]["tasks"][0]["date"] == "2027-01-01"


def test_uncovered_bullet_and_cancellation():
    from ..mira.extraction import uncovered_requests

    assert (
        uncovered_requests("- Confirm the test schedule.", [])[0].title
        == "Confirm the test schedule"
    )
    assert not uncovered_requests("- Confirm the test schedule.\nCancelled.", [])
    assert not uncovered_requests(
        "- Send the agenda tomorrow.",
        [
            Extraction.model_validate(
                {**DRAFT, "tasks": [{**TASK, "excerpt": "Send the agenda"}]}
            ).tasks[0]
        ],
    )


def test_spoken_commitment_without_an_assignee():
    from ..mira.extraction import uncovered_requests

    requests = uncovered_requests(
        "It works. I need to check the numbers tomorrow. Also, email Sam.", []
    )
    assert [task.title for task in requests] == ["Check the numbers", "Email Sam"]
    assert requests[0].due == "tomorrow"
    assert requests[0].excerpt == "I need to check the numbers tomorrow."
    assert all(task.owner is None for task in requests)
    assert not uncovered_requests(
        "I might check the numbers. We already sent the document.", []
    )


def test_review_recovers_a_missed_task_and_checks_quotes():
    review = {
        "missed": [TASK],
        "revisions": [],
        "highlights": ["not in source", "send the agenda"],
    }
    result = collect(json.dumps({**DRAFT, "tasks": []}), review)[-1]["draft"]
    assert result["highlights"] == ["send the agenda"]
    assert result["tasks"][0]["owner"] == "Amina"


def test_review_can_remove_a_duplicate_and_correct_an_owner():
    draft = {**DRAFT, "tasks": [{**TASK, "owner": "Leo"}, TASK]}
    edits = [{"index": 0, "replacement": TASK}, {"index": 1, "replacement": None}]
    result = collect(
        json.dumps(draft), {"revisions": edits, "missed": [], "highlights": []}
    )[-1]["draft"]
    assert [t["owner"] for t in result["tasks"]] == ["Amina"]


def test_clear_pronoun_uses_quoted_name():
    text = "Quick sync with Thabo, he needs to fix the login bug by Friday"
    task = {
        **TASK,
        "excerpt": text,
        "owner": "Thabo",
        "due": "Friday",
        "title": "Fix login",
    }
    draft = Extraction.model_validate({**DRAFT, "tasks": [task]})
    result = verified(draft, NoteInput(text=text, date=DAY))
    assert result["tasks"][0]["owner"] == "Thabo"
    assert result["tasks"][0]["date"] == "2027-01-01"


@pytest.mark.parametrize("actor", ["Thabo", None])
def test_clipped_pronoun_expands_only_for_one_clear_antecedent(actor):
    quote = "he needs to fix the login bug by Friday"
    task = {**TASK, "excerpt": quote, "owner": actor, "due": "Friday"}
    draft = Extraction.model_validate({**DRAFT, "tasks": [task]})
    source = "Quick sync with Thabo, " + quote
    result = verified(draft, NoteInput(text=source, date=DAY))["tasks"][0]
    assert result["owner"] == "Thabo" and result["excerpt"] in source
    assert "Thabo" in result["excerpt"]
    unclear = NoteInput(text="Quick sync with Thabo and Ben, " + quote, date=DAY)
    assert verified(draft, unclear)["tasks"][0]["owner"] == ""


def test_invalid_response_and_timeout_never_produce_a_partial_result():
    events = collect("{}", "{}")
    assert events[-1] == {"type": "error", "code": "invalid"}
    assert sum(e["type"] == "retry" for e in events) == 1
    result = collect(TimeoutError())[-1]
    assert result["draft"]["mode"] == "extractive"
    assert result["draft"]["tasks"][0]["owner"] == "Amina"


def test_http_validation_no_secrets_and_capacity(monkeypatch):
    for key in (
        "GEMINI_API_KEY",
        "FIRESTORE_PROJECT_ID",
        "GOOGLE_APPLICATION_CREDENTIALS",
        "FIRESTORE_EMULATOR_HOST",
    ):
        monkeypatch.delenv(key, raising=False)
    with TestClient(app) as client:
        for text, day in [("   ", DAY), ("private", "2026-02-30"), ("x" * 50001, DAY)]:
            response = client.post("/organise", json={"text": text, "date": day})
            assert response.status_code == 422 and "private" not in response.text
        response = client.post("/organise", json=NOTE.model_dump(mode="json"))
        result = json.loads(response.text.splitlines()[-1])
        assert result["draft"]["mode"] == "extractive"
        assert result["draft"]["tasks"][0]["date"] == "2027-01-01"
        assert response.headers["cache-control"] == "no-store"
        assert client.get("/workspace").status_code == 422
        # Without a database, the page keeps its data in the browser.
        guest = {"X-Mira-Guest": "1" * 64}
        assert client.get("/workspace", headers=guest).json() == {"enabled": False}
        change = {"revision": 0, "save": "a" * 16, "data": None}
        assert client.put("/workspace", headers=guest, json=change).status_code == 503
        app.state.requests.extend([app.state.requests[0]] * 30)
        assert (
            client.post("/organise", json=NOTE.model_dump(mode="json")).status_code
            == 429
        )
