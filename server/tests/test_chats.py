"""Past chats, tested with the local Firestore emulator."""

import asyncio
import json
import logging
import secrets
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from google.api_core.exceptions import PermissionDenied
from google.auth.exceptions import GoogleAuthError

from ..main import app
from ..mira.chats import PAGE, Chats, Conversation
from ..mira.firebase import Firebase
from ..mira.storage import GuestStorage
from .test_storage import TASK, drop, need_emulator, refused, save, with_emulator

GUEST = {"X-Mira-Guest": secrets.token_hex(32)}
FIRST, SECOND = "20261228-090000000-aaaaaa", "20261228-090130500-bbbbbb"
PLANNED = {
    "at": "2026-12-28T09:00:00Z",
    "page": "My tasks · All tasks",
    "question": "Move the overdue task to tomorrow",
    "answer": "I have one task ready to move.",
    "status": "waiting",
    "items": [{"kind": "task", "id": "a", "title": "Review the wireframes"}],
    "changes": [
        {
            "kind": "edit",
            "label": "Edit task",
            "title": "Review the wireframes",
            "lines": ["Due: Yesterday, 27 Dec · 15:00 → Tomorrow, 29 Dec · 15:00"],
        }
    ],
}
ANSWERED = {
    "at": "2026-12-28T09:01:30Z",
    "question": "Thanks, what else is due? 🙂",
    "answer": "Nothing else today.",
}


def talk(messages: dict) -> Conversation:
    """Build the request that the browser sends to save a chat."""
    return Conversation.model_validate(
        {
            "title": "Move the overdue task to tomorrow",
            "created": "2026-12-28T09:00:00Z",
            "total": len(messages),
            "messages": messages,
        }
    )


def test_a_chat_is_kept_with_its_outcome_and_can_be_deleted():
    async def exercise(db):
        secret = secrets.token_hex(32)
        home = GuestStorage(db, secret)
        mine, work = Chats(home), Chats(GuestStorage(db, secret, "b" * 32))
        assert await mine.recent() == {"chats": [], "more": False}
        await mine.save(FIRST, talk({FIRST: PLANNED}))
        await work.save(FIRST, talk({FIRST: ANSWERED}))
        # Confirming the plan updates the first message. The next question adds a second one.
        applied = {**PLANNED, "status": "applied"}
        await mine.save(FIRST, talk({FIRST: applied, SECOND: ANSWERED}))
        [listed] = (await mine.recent())["chats"]
        assert (listed["id"], listed["total"]) == (FIRST, 2)
        assert listed["title"] == PLANNED["question"]
        assert listed["created"] == PLANNED["at"] and listed["updated"].endswith("Z")
        first, second = (await mine.read(FIRST))["messages"]
        assert {key: first[key] for key in applied} == applied and first["id"] == FIRST
        assert {key: second[key] for key in ANSWERED} == ANSWERED
        assert second["changes"] == [] and second["status"] == ""

        # Chats are stored under their profile, and messages under their chat.
        head = home.profile.collection("chats").document(FIRST)
        assert (await head.get()).get("title") == PLANNED["question"]
        message = await head.collection("messages").document(SECOND).get()
        assert message.get("question") == ANSWERED["question"]
        assert message.get("at") == datetime(2026, 12, 28, 9, 1, 30, tzinfo=UTC)

        await mine.delete(FIRST)
        assert await mine.recent() == {"chats": [], "more": False}
        await refused(mine.read(FIRST), 404)
        assert not await head.collection("messages").get()
        assert len((await work.read(FIRST))["messages"]) == 1
        await work.delete()
        await refused(work.read(FIRST), 404)
        # Deleting again is not an error.
        await work.delete()

    with_emulator(exercise)


def test_chats_are_listed_by_last_use_in_pages():
    async def exercise(db):
        chats = Chats(GuestStorage(db, secrets.token_hex(32)))
        keys = [f"20261228-09{n:07}-aaaaaa" for n in range(PAGE + 3)]
        for key in keys:
            await chats.save(key, talk({key: ANSWERED}))
            # The emulator counts in milliseconds, and each chat needs its own time.
            await asyncio.sleep(0.002)
        # Continuing the oldest chat moves it to the top.
        await chats.save(keys[0], talk({keys[0]: ANSWERED, SECOND: ANSWERED}))
        order = [keys[0], *reversed(keys[1:])]
        page = await chats.recent()
        assert [chat["id"] for chat in page["chats"]] == order[:PAGE] and page["more"]
        before = datetime.fromisoformat(page["chats"][-1]["updated"])
        rest = await chats.recent(before)
        assert [chat["id"] for chat in rest["chats"]] == order[PAGE:]
        assert not rest["more"]
        await chats.delete()
        assert await chats.recent() == {"chats": [], "more": False}
        assert not [row async for row in chats.chats.recursive().stream()]

    with_emulator(exercise)


def test_deleting_a_profile_deletes_its_chats():
    async def exercise(db):
        secret = secrets.token_hex(32)
        mine = GuestStorage(db, secret)
        work = GuestStorage(db, secret, secrets.token_hex(16))
        for storage in (mine, work):
            await storage.save(save(0, tasks=[TASK]))
            for key in (FIRST, SECOND):
                await Chats(storage).save(key, talk({FIRST: PLANNED, SECOND: ANSWERED}))
        # An outdated request must not delete anything.
        await refused(work.save(drop(0)))
        assert len((await Chats(work).recent())["chats"]) == 2
        await work.save(drop(1))
        assert not [row async for row in work.chats.recursive().stream()]
        assert len((await Chats(mine).recent())["chats"]) == 2
        assert len((await Chats(mine).read(SECOND))["messages"]) == 2
        await mine.save(drop(1))
        assert not [row async for row in mine.chats.recursive().stream()]

    with_emulator(exercise)


def test_an_invalid_document_is_skipped(caplog):
    async def exercise(db):
        chats = Chats(GuestStorage(db, secrets.token_hex(32)))
        for key in (FIRST, SECOND):
            await chats.save(key, talk({FIRST: PLANNED, SECOND: ANSWERED}))
        await chats.chats.document(FIRST).update({"total": "many"})
        question = chats.chats.document(SECOND).collection("messages").document(FIRST)
        await question.update({"question": 5})
        assert [chat["id"] for chat in (await chats.recent())["chats"]] == [SECOND]
        assert [m["id"] for m in (await chats.read(SECOND))["messages"]] == [SECOND]
        assert "Check its total." in caplog.text
        assert "Check its question." in caplog.text
        await chats.delete()

    with_emulator(exercise)


def test_routes_separate_guests_and_profiles(monkeypatch):
    need_emulator()
    monkeypatch.setenv("FIRESTORE_PROJECT_ID", "demo-mira")
    path = f"/workspace/chats/{FIRST}"
    body = talk({FIRST: PLANNED}).model_dump(mode="json")
    work = {**GUEST, "X-Mira-Profile": "c" * 32}
    with TestClient(app) as client:
        assert client.put(path, headers=GUEST, json=body).json() == {"saved": 1}
        [message] = client.get(path, headers=GUEST).json()["messages"]
        assert message["at"] == PLANNED["at"]
        for headers in [work, {"X-Mira-Guest": secrets.token_hex(32)}]:
            assert client.get(path, headers=headers).status_code == 404
            listed = client.get("/workspace/chats", headers=headers).json()
            assert listed == {"chats": [], "more": False}
        [listed] = client.get("/workspace/chats", headers=GUEST).json()["chats"]
        assert listed["id"] == FIRST
        older = client.get("/workspace/chats", headers=GUEST, params={"before": listed["updated"]})  # fmt: skip
        assert older.json() == {"chats": [], "more": False}
        assert client.delete(path, headers=GUEST).json() == {"deleted": True}
        assert client.delete("/workspace/chats", headers=GUEST).status_code == 200


def test_chats_are_unavailable_without_a_database(monkeypatch):
    monkeypatch.delenv("FIRESTORE_EMULATOR_HOST", raising=False)
    with TestClient(app) as client:
        assert client.get("/workspace", headers=GUEST).json() == {"enabled": False}
        assert client.get("/workspace/chats", headers=GUEST).status_code == 503


@pytest.fixture
def unreachable(monkeypatch):
    """Configure a database at an address that doesn't respond."""
    monkeypatch.setenv("FIRESTORE_PROJECT_ID", "demo-mira")
    monkeypatch.setenv("FIRESTORE_EMULATOR_HOST", "127.0.0.1:9")


def test_chat_requests_are_checked_before_the_database(unreachable):
    path = f"/workspace/chats/{FIRST}"
    body = talk({FIRST: PLANNED}).model_dump(mode="json")
    with TestClient(app) as client:
        assert client.get("/workspace/chats").status_code == 422
        # Ids become part of a document path, so they can't contain a slash.
        for wrong in ["x", FIRST + "x", "..%2F" + FIRST]:
            reply = client.get(f"/workspace/chats/{wrong}", headers=GUEST)
            assert reply.status_code in {404, 422}
        for change in [
            {"messages": {"../other": PLANNED}},
            {"messages": {}},
            {"created": "2026-12-28"},
            {"profile": "Another place"},
        ]:
            reply = client.put(path, headers=GUEST, json={**body, **change})
            assert reply.status_code == 422
        reply = client.get("/workspace/chats?before=yesterday", headers=GUEST)
        assert reply.status_code == 422


def test_a_refused_request_is_logged_without_its_content(
    unreachable, monkeypatch, caplog
):
    async def refuse(*_):
        raise PermissionDenied("Review the wireframes")

    caplog.set_level(logging.WARNING)
    monkeypatch.setattr(Chats, "save", refuse)
    with TestClient(app) as client:
        body = talk({FIRST: PLANNED}).model_dump(mode="json")
        reply = client.put(f"/workspace/chats/{FIRST}", headers=GUEST, json=body)
    assert reply.status_code == 503
    assert "PermissionDenied" in caplog.text and "wireframes" not in caplog.text


def test_the_hosted_service_signs_in_without_a_stored_key(monkeypatch):
    monkeypatch.delenv("FIRESTORE_EMULATOR_HOST", raising=False)
    monkeypatch.setenv("FIRESTORE_PROJECT_ID", "demo-mira")
    provider = "projects/1/locations/global/workloadIdentityPools/p/providers/v"
    monkeypatch.setenv("MIRA_WIF_PROVIDER", provider)
    opened, asked = Firebase(), []
    with pytest.raises(GoogleAuthError):
        opened.identity.get_subject_token(None, None)
    opened.identity.token = "from-vercel"

    def google(url, method="GET", body=None, headers=None, **_):
        asked.append((url, body.decode() if isinstance(body, bytes) else body))
        reply = {
            "access_token": "for-an-hour",
            "issued_token_type": "urn:ietf:params:oauth:token-type:access_token",
            "token_type": "Bearer",
            "expires_in": 3600,
        }
        return SimpleNamespace(status=200, headers={}, data=json.dumps(reply).encode())

    credentials = opened.store._credentials
    credentials.refresh(google)
    assert credentials.token == "for-an-hour" and credentials.valid
    [(url, body)] = asked
    assert "sts.googleapis.com" in url
    assert "from-vercel" in body and "auth%2Fdatastore" in body
    opened.close()
