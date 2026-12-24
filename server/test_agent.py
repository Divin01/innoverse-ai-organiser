import asyncio
import json
from datetime import date
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from .mira.agent import DEFAULT_MODEL, analyse
from .mira.extraction import Extraction, InvalidDraft, NoteInput, deadline, verified
from .main import app

DAY = "2026-12-31"
TEXT = "Amina will send the agenda to Leo tomorrow."
NOTE = NoteInput(text=TEXT, date=DAY)
TASK = {
    "title": "Send the agenda",
    "owner": "Amina",
    "due": "tomorrow",
    "excerpt": TEXT,
}
DRAFT = {"title": "Meeting prep", "summary": TEXT, "tasks": [TASK]}


@pytest.mark.parametrize(
    "phrase, expected",
    [
        ("today", DAY),
        ("Tomorrow", "2027-01-01"),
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
    assert action["owner"] == action["date"] == ""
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
        assert kwargs["store"] is False and kwargs["stream"] is True
        assert kwargs["response_format"]["mime_type"] == "application/json"
        item = next(outputs)
        if isinstance(item, Exception):
            raise item
        return Stream(item)

    async def run():
        client = SimpleNamespace(
            aio=SimpleNamespace(interactions=SimpleNamespace(create=create))
        )
        return [event async for event in analyse(client, DEFAULT_MODEL, NOTE)]

    return asyncio.run(run())


def test_stream_and_correction():
    events = collect('{"title":', json.dumps(DRAFT))
    assert [e["type"] for e in events] == [
        "reading",
        "checking",
        "retry",
        "actions",
        "actions",
        "checking",
        "result",
    ]
    assert events[-1]["draft"]["tasks"][0]["date"] == "2027-01-01"


def test_invalid_response_and_timeout_never_produce_a_partial_result():
    events = collect("{}", "{}")
    assert events[-1] == {"type": "error", "code": "invalid"}
    assert sum(e["type"] == "retry" for e in events) == 1
    assert collect(TimeoutError())[-1] == {"type": "error", "code": "timeout"}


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
        assert response.json() == {"type": "error", "code": "setup"}
        assert response.headers["cache-control"] == "no-store"
        assert client.get("/workspace").status_code == 422
        assert (
            client.get("/workspace", headers={"X-Mira-Guest": "1" * 64}).status_code
            == 503
        )
        app.state.requests.extend([app.state.requests[0]] * 30)
        assert (
            client.post("/organise", json=NOTE.model_dump(mode="json")).status_code
            == 429
        )
