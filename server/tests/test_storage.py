"""Saved workspaces, tested with the local Firestore emulator."""

import asyncio
import base64
import hmac
import json
import os
import secrets
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException
from fastapi.testclient import TestClient
from google.cloud import firestore

from ..main import app
from ..mira.storage import GuestStorage, Save, Settings

NOTE = {
    "id": "sync",
    "title": "Design sync",
    "summary": "A simpler first step.",
    "date": "2026-12-28",
    "time": "10:15",
    "projectId": "design",
    "colour": "violet",
    "insights": [{"kind": "Decision", "text": "Simplify", "excerpt": "We agreed"}],
    "text": "We agreed on a simpler first step. Nia books the room.",
}
TASK = {
    "id": "room",
    "title": "Book the room",
    "owner": "Nia",
    "date": "2026-12-30",
    "time": "09:30",
    "projectId": "design",
    "pinned": True,
    "completed": "",
    "noteId": "sync",
    "excerpt": "Nia books the room.",
}
PROJECT = {"id": "design", "name": "Design", "colour": "violet"}


def save(revision: int, name="Alex Gray", removed=None, order=None, **rows) -> Save:
    """Build the request that the browser sends: changed rows and the complete order."""
    order = order or {
        kind: [row["id"] for row in value] for kind, value in rows.items()
    }
    return Save.model_validate(
        {
            "revision": revision,
            "save": str(uuid4()),
            "data": {"name": name, "theme": "auto", "order": order, "removed": removed or {}, **rows},
        }
    )  # fmt: skip


def drop(revision: int) -> Save:
    return Save(revision=revision, save=str(uuid4()), data=None)


def need_emulator():
    if not os.environ.get("FIRESTORE_EMULATOR_HOST", "").startswith("127.0.0.1:"):
        pytest.skip("Set FIRESTORE_EMULATOR_HOST to a loopback emulator to run")


def with_emulator(exercise):
    need_emulator()

    async def run():
        db = firestore.AsyncClient(project="demo-mira")
        await exercise(db)
        db.close()

    asyncio.run(run())


async def refused(work, code=409):
    with pytest.raises(HTTPException) as failure:
        await work
    assert failure.value.status_code == code


def test_headers_and_saves_are_checked_before_the_database(monkeypatch):
    monkeypatch.delenv("FIRESTORE_EMULATOR_HOST", raising=False)
    good = {"X-Mira-Guest": secrets.token_hex(32)}
    with TestClient(app) as client:
        for key in ["bad-id", "", "a" * 33]:
            headers = {**good, "X-Mira-Profile": key}
            assert client.get("/workspace", headers=headers).status_code == 422
            body = {"revision": 0, "save": str(uuid4()), "data": None}
            assert (
                client.put("/workspace", headers=headers, json=body).status_code == 422
            )
        for change in [
            {"order": {"tasks": ["../other"]}},
            {"tasks": [{**TASK, "id": "a/b"}]},
            {"tasks": [{**TASK, "date": "tomorrow"}]},
            {"name": ""},
        ]:
            body = save(0, tasks=[TASK]).model_dump()
            body["data"] |= change
            assert client.put("/workspace", headers=good, json=body).status_code == 422
        body = save(0, tasks=[TASK]).model_dump()
        assert client.put("/workspace", headers=good, json=body).status_code == 503


def test_each_record_is_a_readable_document():
    async def exercise(db):
        secret = secrets.token_hex(32)
        guest = GuestStorage(db, secret)
        assert await guest.read() == {"revision": 0, "data": None}
        first = save(0, projects=[PROJECT], notes=[NOTE], tasks=[TASK])
        assert await guest.save(first) == {"revision": 1}
        # Repeating the same save has no effect.
        assert await guest.save(first) == {"revision": 1}

        home = db.collection("guests").document(guest.id)
        assert secret not in guest.id and len(guest.id) == 24
        about = (await home.get()).to_dict()
        assert (about["active"], about["name"]) == ("default", "Alex Gray")
        profile = home.collection("profiles").document("default")
        found = (await profile.get()).to_dict()
        assert found["name"] == "Alex Gray"
        assert found["counts"] == {"projects": 1, "notes": 1, "tasks": 1}
        task = (await profile.collection("tasks").document("room").get()).to_dict()
        assert (task["title"], task["owner"]) == ("Book the room", "Nia")
        assert task["created"] == task["updated"] and "description" not in task
        saved = (await guest.read())["data"]
        assert saved == {
            "name": "Alex Gray", "theme": "auto", "projects": [PROJECT], "notes": [NOTE], "tasks": [TASK],
        }  # fmt: skip

        # A save contains changed records only. New ones come first, cleared fields are deleted.
        done = {**TASK, "completed": "2026-12-29", "completedTime": "08:00"}
        del done["time"]
        extra = {**TASK, "id": "extra", "title": "Send the recap"}
        second = save(
            1, tasks=[done, extra], removed={"projects": ["design"]},
            order={"notes": ["sync"], "tasks": ["extra", "room"]},
        )  # fmt: skip
        assert await guest.save(second) == {"revision": 2}
        saved = (await guest.read())["data"]
        assert saved["tasks"] == [extra, done]
        assert saved["projects"] == [] and saved["notes"] == [NOTE]
        after = (await profile.collection("tasks").document("room").get()).to_dict()
        assert after["created"] == task["created"] < after["updated"]
        assert "time" not in after

        assert await guest.save(drop(2)) == {"revision": 0}
        assert await guest.save(drop(2)) == {"revision": 0}
        assert await guest.read() == {"revision": 0, "data": None}
        assert not (await home.get()).exists
        for kind in ("projects", "notes", "tasks"):
            assert not await profile.collection(kind).get()

    with_emulator(exercise)


def test_an_outdated_save_is_refused():
    async def exercise(db):
        guest = GuestStorage(db, secrets.token_hex(32))
        await guest.save(save(0, tasks=[TASK]))
        both = [save(1, name=name, tasks=[TASK]) for name in ("One", "Two")]
        replies = await asyncio.gather(
            *(guest.save(change) for change in both), return_exceptions=True
        )
        assert {"revision": 2} in replies
        [lost] = [reply for reply in replies if isinstance(reply, HTTPException)]
        assert lost.status_code == 409
        await refused(guest.save(save(1, tasks=[TASK])))
        await refused(guest.save(drop(1)))
        assert (await guest.read())["revision"] == 2
        await guest.save(drop(2))
        # An outdated save can't restore a deleted profile.
        await refused(guest.save(save(2, tasks=[TASK])))

    with_emulator(exercise)


def test_profiles_are_listed_and_separated():
    async def exercise(db):
        secret, a, b = secrets.token_hex(32), secrets.token_hex(16), secrets.token_hex(16)  # fmt: skip
        primary, alex, jamie = (GuestStorage(db, secret, key) for key in ("", a, b))
        stranger = GuestStorage(db, secrets.token_hex(32), a)
        await alex.save(save(0, notes=[NOTE]))
        await jamie.save(save(0, name="Jamie Green", projects=[PROJECT]))
        await primary.save(save(0, name="Divin Daniel", tasks=[TASK]))
        listed = {row["id"]: row["name"] for row in await primary.profiles()}
        assert listed == {a: "Alex Gray", b: "Jamie Green"}
        assert await stranger.profiles() == []
        assert (await stranger.read())["data"] is None
        assert (await alex.read())["data"]["notes"] == [NOTE]
        assert (await jamie.read())["data"]["notes"] == []
        # The guest document contains the active profile.
        about = (await primary.guest.get()).to_dict()
        assert (about["active"], about["name"]) == (b, "Jamie Green")
        # Saving a profile in the background doesn't activate it.
        quiet = GuestStorage(db, secret, a, active=False)
        now = (await quiet.read())["revision"]
        await quiet.save(save(now, notes=[NOTE]))
        assert (await primary.guest.get()).to_dict()["active"] == b
        await primary.guest.delete()
        await alex.save(drop(2))
        assert [row["id"] for row in await primary.profiles()] == [b]
        # No profile is active after the active one was deleted.
        assert (await primary.guest.get()).to_dict()["active"] == ""
        await jamie.save(drop(1))
        await primary.save(drop(1))
        assert await primary.profiles() == []

    with_emulator(exercise)


def test_incomplete_and_invalid_records_are_handled():
    async def exercise(db):
        guest = GuestStorage(db, secrets.token_hex(32))
        await guest.save(save(0, tasks=[TASK]))
        tasks = guest.profile.collection("tasks")
        await tasks.document("typed").set({"title": "Only a title"})
        await tasks.document("broken").set({"title": "Wrong date", "date": 5})
        saved = (await guest.read())["data"]["tasks"]
        assert [task["id"] for task in saved] == ["typed", "room"]
        assert saved[0]["owner"] == "" and saved[0]["pinned"] is False
        # Deleting a profile also deletes records that are missing in the stored order.
        await guest.save(save(1, removed={"tasks": ["typed"]}, order={"tasks": ["room"]}))  # fmt: skip
        assert [row.id for row in await tasks.get()] == ["broken", "room"]
        await guest.save(drop(2))
        assert not await tasks.get()

    with_emulator(exercise)


def test_a_large_workspace_fits():
    async def exercise(db):
        guest = GuestStorage(db, secrets.token_hex(32))
        tasks = [{**TASK, "id": f"t{n}", "title": f"Task {n}"} for n in range(900)]
        assert await guest.save(save(0, tasks=tasks)) == {"revision": 1}
        assert (await guest.read())["data"]["tasks"] == tasks
        assert await guest.save(drop(1)) == {"revision": 0}
        assert not await guest.profile.collection("tasks").limit(1).get()

    with_emulator(exercise)


def test_dark_mode_of_earlier_versions_is_kept():
    assert Settings.model_validate({"dark": True}).theme == "dark"
    assert Settings.model_validate({"dark": False}).theme == "auto"
    assert Settings.model_validate({"dark": True, "theme": "light"}).theme == "light"


def test_the_previous_layout_is_migrated():
    async def exercise(db):
        secret, key = secrets.token_hex(32), secrets.token_hex(16)

        def seal(label, text):
            raw = hmac.digest(secret.encode(), label.encode(), "sha256")
            return Fernet(base64.urlsafe_b64encode(raw)).encrypt(text.encode())

        guest = GuestStorage(db, secret, key)
        data = {"name": "Alex Gray", "dark": True, "projects": [PROJECT], "notes": [NOTE], "tasks": [TASK]}  # fmt: skip
        old = guest.old
        await old.doc.set({"snapshot": seal("profile/" + key, json.dumps(data)), "revision": 7})  # fmt: skip
        await old.directory.set(
            {
                "p_" + key: seal("profile-directory", "Alex Gray"),
                "p_" + "f" * 32: seal("profile-directory", "Jamie Green"),
            }
        )
        assert {row["name"] for row in await guest.profiles()} == {"Alex Gray", "Jamie Green"}  # fmt: skip
        del data["dark"]
        assert await guest.read() == {"revision": 0, "data": {**data, "theme": "dark"}}
        await guest.save(save(0, projects=[PROJECT], notes=[NOTE], tasks=[TASK]))
        assert not (await old.doc.get()).exists
        assert list((await old.directory.get()).to_dict()) == ["p_" + "f" * 32]
        assert (await guest.read())["data"]["tasks"] == [TASK]
        assert len(await guest.profiles()) == 2
        await guest.save(drop(1))
        await old.directory.delete()

    with_emulator(exercise)
