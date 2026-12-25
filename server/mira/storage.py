"""Encrypted profile snapshots and a private directory for each guest browser."""

import asyncio
import base64
import hashlib
import hmac
from typing import Annotated, Literal
from weakref import WeakValueDictionary

from cryptography.fernet import Fernet
from fastapi import HTTPException
from google.cloud import firestore
from pydantic import BaseModel, ConfigDict, Field

from .extraction import Schema


class Workspace(BaseModel):
    model_config = ConfigDict(extra="forbid")
    starter: Literal["added", "cleared"] | None = None
    name: str = Field(max_length=50)
    dark: bool
    projects: list[dict]
    notes: list[dict]
    tasks: list[dict]


class Write(Schema):
    revision: Annotated[int, Field(strict=True, ge=0)]
    data: Workspace | None


# Coalesce contention from two tabs on one worker. The database transaction
# remains the authority across workers, including when Vercel scales out.
_write_locks: WeakValueDictionary[tuple, asyncio.Lock] = WeakValueDictionary()


class GuestStorage:
    def __init__(self, db: firestore.AsyncClient, secret: str, profile: str = ""):
        # Use the same per-profile key as the original Next.js forwarder.
        # The default guest remains compatible with pre-profile snapshots.
        def derived(label: str):
            return hmac.digest(secret.encode(), label.encode(), "sha256")

        self.profile = profile
        key = derived("profile/" + profile) if profile else bytes.fromhex(secret)
        self.cipher = Fernet(base64.urlsafe_b64encode(key))
        self.doc = db.collection("mira_workspaces").document(
            hashlib.sha256(key).hexdigest()
        )
        index = derived("profile-directory")
        self.index_cipher = Fernet(base64.urlsafe_b64encode(index))
        self.directory = db.collection("mira_profiles").document(
            hashlib.sha256(index).hexdigest()
        )
        self.db = db

    async def profiles(self):
        row = await self.directory.get(timeout=6)
        return [
            {"id": key[2:], "name": self.index_cipher.decrypt(value).decode()}
            for key, value in (row.to_dict() or {}).items()
            if key.startswith("p_")
        ]

    async def read(self):
        current = await self.doc.get(timeout=6)
        if not current.exists:
            return {"revision": 0, "data": None}
        data = self.cipher.decrypt(current.get("snapshot"))
        return {
            "revision": current.get("revision"),
            "data": Workspace.model_validate_json(data).model_dump(exclude_none=True),
        }

    async def save(self, change: Write):
        content = (
            change.data.model_dump_json(exclude_none=True).encode()
            if change.data
            else None
        )
        if content and len(content) > 700_000:
            raise HTTPException(413)

        @firestore.async_transactional
        async def commit(transaction):
            current = await self.doc.get(transaction=transaction, timeout=6)
            revision = current.get("revision") if current.exists else 0
            if revision != change.revision:
                # A dropped acknowledgement can be retried without duplicating the save.
                if (
                    content
                    and current.exists
                    and self.cipher.decrypt(current.get("snapshot")) == content
                ):
                    return {"revision": revision}
                raise HTTPException(409)
            # Only write the directory on creation, renaming or deletion.
            # Merge a single field so concurrent profiles cannot erase each other.
            if self.profile:
                previous_name = None
                if current.exists:
                    previous_name = Workspace.model_validate_json(
                        self.cipher.decrypt(current.get("snapshot"))
                    ).name
                if not change.data or change.data.name != previous_name:
                    entry = (
                        self.index_cipher.encrypt(change.data.name.encode())
                        if change.data
                        else firestore.DELETE_FIELD
                    )
                    transaction.set(
                        self.directory, {"p_" + self.profile: entry}, merge=True
                    )
            if content is None:
                transaction.delete(self.doc)
                return {"revision": 0}
            transaction.set(
                self.doc,
                {
                    "revision": revision + 1,
                    "snapshot": self.cipher.encrypt(content),
                    "updated": firestore.SERVER_TIMESTAMP,
                },
            )
            return {"revision": revision + 1}

        lock_key = (asyncio.get_running_loop(), self.doc.path)
        lock = _write_locks.setdefault(lock_key, asyncio.Lock())
        async with lock:
            return await commit(self.db.transaction())
