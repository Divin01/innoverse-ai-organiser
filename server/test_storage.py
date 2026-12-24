"""Integration checks run only against a loopback Firestore emulator."""

import asyncio
import os
import secrets

import pytest
from fastapi import HTTPException
from google.cloud import firestore

from .mira.storage import GuestStorage, Write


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
        assert (await first.read())["data"].model_dump() == data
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
            await first.save(Write(revision=2, data={**data, "name": "x" * 700_000}))
        assert failure.value.status_code == 413
        assert (await first.read())["revision"] == 2
        assert await first.save(Write(revision=2, data=None)) == {"revision": 0}
        assert (await first.read())["data"] is None
        db.close()

    asyncio.run(exercise())
