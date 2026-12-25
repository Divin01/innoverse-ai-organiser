"""Synthetic chat, no provider credentials or personal transcript required."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from .mira.agent import resolve_flags
from .mira.extraction import Action, Extraction, NoteInput, project_name, verified
from .mira.extractive import fallback
from .mira.meeting import get_turns
from .mira.reference import anchor

REPLY = "Sure, I'll set up the test environment tomorrow morning before 11:00. And yes still on track for the latency report on Thursday afternoon"
CHAT = f"""WhatsApp Group: Project Finch — Infra
14:02 - Ana: We need someone to rotate the keys before Friday—leave that open for standup.
14:03 - Ana: Lee, can you set up the test environment tomorrow morning?
14:04 - Lee: On leave. Kim can you cover the setup instead?
14:05 - Kim: {REPLY}
14:06 - Unknown number: Could we change fonts?
14:07 - Ana: No, release freeze until 22 January 2027."""
NOTE = NoteInput(text=CHAT, date="2027-01-04", reference="selected")


def test_chat_uses_reference_not_milestone():
    assert anchor(NOTE) == (NOTE, None)
    assert anchor(NOTE.model_copy(update={"reference": "auto"}))[1]["type"] == "clarify"
    assert project_name(CHAT, None) == "Project Finch"
    assert [t.speaker for t in get_turns(CHAT)] == [
        "Ana",
        "Ana",
        "Lee",
        "Kim",
        "",
        "Ana",
    ]


def test_local_classifier_follows_the_accepted_handoff():
    chat = CHAT.replace(
        "14:03 -",
        "14:02 - Ana: The audit moved. We need that guide done by 12 January instead.\n"
        "14:03 - Ben: got it I'll get the API guide done by 12 Jan as discussed\n14:03 -",
    )
    result = fallback(NOTE.model_copy(update={"text": chat}))
    assert [(t["owner"], t["date"]) for t in result["tasks"]] == [
        ("", "2027-01-07"),
        ("Ben", "2027-01-12"),
        ("Kim", "2027-01-05"),
        ("Kim", "2027-01-07"),
    ]
    assert all(not t.get("ask") for t in result["tasks"])


def test_clipped_quote_recovers_adjacent_timing_only():
    a = Action(
        title="Set up the test environment",
        owner="Kim",
        excerpt="I'll set up the test environment",
        due=None,
    )
    draft = Extraction(title="Finch", summary="Review", tasks=[a])
    item = verified(draft, NOTE)["tasks"][0]
    assert (
        item["date"] == "2027-01-05" and item["time"] == "10:59" and not item.get("ask")
    )
    other = NOTE.model_copy(
        update={"text": "Kim: I'll set up the test environment\nLee: tomorrow at 15:00"}
    )
    assert not verified(draft, other)["tasks"][0]["date"]


def test_two_commitments_same_turn_and_explicit_vacancy():
    tasks = [
        Action(
            title="Set up the test environment",
            owner=None,
            excerpt=REPLY,
            due="tomorrow",
            uncertain="both",
        ),
        Action(
            title="Send the latency report",
            owner=None,
            excerpt=REPLY,
            due=None,
            uncertain="both",
        ),
        Action(
            title="Rotate keys",
            owner="Ana",
            excerpt=CHAT.splitlines()[1],
            due="before Friday",
            uncertain="owner",
        ),
    ]
    result = verified(Extraction(title="Finch", summary="Review", tasks=tasks), NOTE)[
        "tasks"
    ]
    assert [(t["owner"], t["date"], t.get("time")) for t in result] == [
        ("Kim", "2027-01-05", "10:59"),
        ("Kim", "2027-01-07", None),
        ("", "2027-01-07", None),
    ]
    assert all(
        t["excerpt"] in CHAT and not t.get("ask") and not t["check"] for t in result
    )
    assert "latency" not in result[0]["excerpt"] and "11:00" not in result[1]["excerpt"]


@pytest.mark.parametrize(
    "quote, accepted",
    [
        (REPLY.split(".")[0], True),
        ("I will set up the test environment tomorrow", False),
    ],
)
def test_recheck_requires_evidence(quote, accepted):
    task = {
        "title": "Set up the test environment",
        "owner": "",
        "date": "",
        "excerpt": "the test environment",
        "ask": ["owner", "deadline"],
    }
    payload = {
        "revisions": [
            {
                "index": 0,
                "replacement": {
                    "title": task["title"],
                    "owner": "Kim",
                    "due": "tomorrow",
                    "excerpt": quote,
                },
            }
        ],
        "insights": [],
        "missed": [],
    }
    create = AsyncMock(
        return_value=SimpleNamespace(
            status="completed", output_text=json.dumps(payload)
        )
    )
    client = SimpleNamespace(
        aio=SimpleNamespace(interactions=SimpleNamespace(create=create))
    )
    result = {"tasks": [task]}
    asyncio.run(resolve_flags(client, "test", NOTE, result))
    assert create.await_count == 1
    assert (result["tasks"][0]["owner"] == "Kim") == accepted
    if not accepted:
        assert result["tasks"] == [task]
