"""One encrypted, versioned snapshot per guest browser. No collection scans."""

import asyncio
import base64
import hashlib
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
    name: str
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
    def __init__(self, db: firestore.AsyncClient, secret: str):
        key = bytes.fromhex(secret)
        self.cipher = Fernet(base64.urlsafe_b64encode(key))
        self.doc = db.collection("mira_workspaces").document(
            hashlib.sha256(key).hexdigest()
        )
        self.db = db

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
