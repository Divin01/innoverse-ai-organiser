"""Integration checks run only against a loopback Firestore emulator."""

import asyncio
import os
import secrets

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from google.cloud import firestore

from .main import app
from .mira.storage import GuestStorage, Write


def test_profile_header_is_validated_before_database_access():
    with TestClient(app) as client:
        for key in ["bad-id", "", "a" * 33]:
            headers = {"X-Mira-Guest": secrets.token_hex(32), "X-Mira-Profile": key}
            assert client.get("/workspace", headers=headers).status_code == 422
            assert (
                client.put(
                    "/workspace", headers=headers, json={"revision": 0, "data": None}
                ).status_code
                == 422
            )


def test_guest_transactions():
    if not os.environ.get("FIRESTORE_EMULATOR_HOST", "").startswith("127.0.0.1:"):
        pytest.skip("Set FIRESTORE_EMULATOR_HOST to a loopback emulator to run")

    async def exercise():
        db = firestore.AsyncClient(project="demo-mira")
        first = GuestStorage(db, secrets.token_hex(32))
        second = GuestStorage(db, secrets.token_hex(32))
        data = {
            "name": "Test",
            "dark": False,
            "projects": [],
            "notes": [{"id": "n", "text": "first note"}],
            "tasks": [{"noteId": "n"}],
        }
        change = Write(revision=0, data=data)
        assert await first.save(change) == {"revision": 1}
        assert await first.save(change) == {"revision": 1}
        assert (await first.read())["data"] == data
        assert b"first note" not in (await first.doc.get()).get("snapshot")
        assert await second.read() == {"revision": 0, "data": None}

        changes = [
            Write(revision=1, data={**data, "name": name}) for name in ("One", "Two")
        ]
        replies = await asyncio.gather(
            *(first.save(c) for c in changes), return_exceptions=True
        )
        assert {"revision": 2} in replies
        assert any(
            isinstance(reply, HTTPException) and reply.status_code == 409
            for reply in replies
        )
        with pytest.raises(HTTPException) as failure:
            await first.save(
                Write(revision=2, data={**data, "notes": [{"text": "x" * 700_000}]})
            )
        assert failure.value.status_code == 413
        assert (await first.read())["revision"] == 2
        assert await first.save(Write(revision=2, data=None)) == {"revision": 0}
        assert (await first.read())["data"] is None
        db.close()

    asyncio.run(exercise())


def test_guest_profile_directory_and_isolation():
    if not os.environ.get("FIRESTORE_EMULATOR_HOST", "").startswith("127.0.0.1:"):
        pytest.skip("Set FIRESTORE_EMULATOR_HOST to a loopback emulator to run")

    async def exercise():
        db = firestore.AsyncClient(project="demo-mira")
        secret, profile_a, profile_b = (
            secrets.token_hex(32),
            secrets.token_hex(16),
            secrets.token_hex(16),
        )
        primary = GuestStorage(db, secret)
        a, b = (GuestStorage(db, secret, p) for p in (profile_a, profile_b))
        other = GuestStorage(db, secrets.token_hex(32), profile_a)
        data = {
            "name": "Alex Gray",
            "dark": False,
            "projects": [],
            "notes": [{"text": "original"}],
            "tasks": [],
        }
        await asyncio.gather(
            a.save(Write(revision=0, data=data)),
            b.save(
                Write(revision=0, data={**data, "name": "Jamie Green", "notes": []})
            ),
        )
        assert {row["id"]: row["name"] for row in await primary.profiles()} == {
            profile_a: "Alex Gray",
            profile_b: "Jamie Green",
        }
        assert (
            b"Alex Gray"
            not in (await primary.directory.get()).to_dict()["p_" + profile_a]
        )
        assert (await primary.read())["data"] is None and (await other.read())[
            "data"
        ] is None
        assert not await other.profiles()
        assert (await a.read())["data"]["notes"] == [{"text": "original"}]
        assert (await b.read())["data"]["notes"] == []
        await a.save(Write(revision=1, data=None))
        assert await primary.profiles() == [{"id": profile_b, "name": "Jamie Green"}]
        assert (await b.read())["data"]["name"] == "Jamie Green"
        await b.save(Write(revision=1, data=None))
        await primary.directory.delete()
        db.close()

    asyncio.run(exercise())
