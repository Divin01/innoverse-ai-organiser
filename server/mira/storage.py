"""Everything a guest keeps, laid out in Firestore the way the app shows it.

guests/{guest}                                one browser, and the profile it has open
  profiles/{profile}                          name, theme, counts and the order of each list
    projects/{id}  notes/{id}  tasks/{id}     one readable document per record
    chats/{id}                                past conversations, see chats.py

Only this service can reach the database. A guest's id is a hash of the secret in their cookie,
so knowing an id opens nothing.
"""

import asyncio
import base64
import hashlib
import hmac
import logging
import re
from typing import Annotated, Literal
from weakref import WeakValueDictionary

from cryptography.fernet import Fernet
from fastapi import HTTPException
from google.cloud import firestore
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .desk import Colour

log = logging.getLogger(__name__)
Key = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,80}$")]
Day = Annotated[str, Field(pattern=r"^(?:\d{4}-\d\d-\d\d)?$")]
Clock = Annotated[str, Field(pattern=r"^\d\d:\d\d$")]


class Record(BaseModel):
    """One document. Only a title or name is required, so a record typed into the console works."""

    model_config = ConfigDict(extra="ignore")
    id: Key


class Project(Record):
    name: str
    colour: Colour = "violet"


class Insight(BaseModel):
    kind: Literal["Decision", "Priority", "Risk", "Open question"]
    text: str
    excerpt: str = ""


class Note(Record):
    title: str
    summary: str = ""
    date: Day = ""
    time: Clock | None = None
    projectId: str = ""
    colour: Colour = "violet"
    insights: list[Insight] | None = None
    highlights: list[str] | None = None
    text: str = ""


class Task(Record):
    title: str
    description: str | None = None
    owner: str = ""
    date: Day = ""
    time: Clock | None = None
    projectId: str = ""
    pinned: bool = False
    completed: Day = ""
    completedTime: Clock | None = None
    noteId: str | None = None
    excerpt: str | None = None
    speaker: str | None = None
    timestamp: str | None = None


RECORDS: dict[str, type[Record]] = {"projects": Project, "notes": Note, "tasks": Task}


class Settings(BaseModel):
    name: str = Field(default="", max_length=50)
    dark: bool = False
    starter: Literal["added", "cleared"] | None = None


class Contents(Settings):
    """A whole profile."""

    projects: list[Project] = []
    notes: list[Note] = []
    tasks: list[Task] = []


class Ids(BaseModel):
    projects: list[Key] = []
    notes: list[Key] = []
    tasks: list[Key] = []


class Change(Contents):
    """What differs from the last save: new and edited records, the ids that went, and the order."""

    name: str = Field(min_length=1, max_length=50)
    order: Ids
    removed: Ids = Ids()


class Save(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: Annotated[int, Field(strict=True, ge=0)]
    # Names this one save. If its answer got lost, sending it again changes nothing.
    save: str = Field(pattern=r"^[0-9a-f-]{16,40}$")
    # Nothing at all removes the profile.
    data: Change | None


def guest_id(secret: str) -> str:
    return hmac.digest(secret.encode(), b"guest", "sha256").hex()[:24]


def readable(model: type[BaseModel], row, kind: str) -> dict | None:
    """One document as the browser reads it. An unreadable edit must not hide the others."""
    try:
        found = model.model_validate({**row.to_dict(), "id": row.id})
    except ValidationError as exc:
        fields = {".".join(map(str, error["loc"])) for error in exc.errors()}
        log.warning("Skipped one of the %s. Check its %s.", kind, ", ".join(fields))
        return None
    return {"id": row.id, **found.model_dump(mode="json", exclude_none=True)}


# Coalesce contention from two tabs on one worker. The database transaction
# remains the authority across workers, including when Vercel scales out.
_write_locks: WeakValueDictionary[tuple, asyncio.Lock] = WeakValueDictionary()


class Snapshot:
    """The layout until 28 December 2026: a whole profile in one encrypted document.

    It is read when its browser returns, and the first save in the new layout removes it.
    """

    def __init__(self, db: firestore.AsyncClient, secret: str, profile: str):
        def derived(label: str):
            return hmac.digest(secret.encode(), label.encode(), "sha256")

        def place(collection: str, key: bytes):
            return db.collection(collection).document(hashlib.sha256(key).hexdigest())

        self.key = derived("profile/" + profile) if profile else bytes.fromhex(secret)
        self.index = derived("profile-directory")
        self.entry = "p_" + profile
        self.doc = place("mira_workspaces", self.key)
        self.directory = place("mira_profiles", self.index)

    @staticmethod
    def unlock(key: bytes, value: bytes) -> bytes:
        return Fernet(base64.urlsafe_b64encode(key)).decrypt(value)

    async def read(self) -> dict | None:
        found = await self.doc.get(timeout=6)
        if not found.exists:
            return None
        data = self.unlock(self.key, found.get("snapshot"))
        return Contents.model_validate_json(data).model_dump(exclude_none=True)

    async def names(self) -> dict[str, str]:
        found = (await self.directory.get(timeout=6)).to_dict() or {}
        return {
            entry[2:]: self.unlock(self.index, value).decode()
            for entry, value in found.items()
        }

    async def others(self, transaction) -> dict:
        found = await self.directory.get(transaction=transaction, timeout=6)
        return {k: v for k, v in (found.to_dict() or {}).items() if k != self.entry}

    def remove(self, transaction, others: dict):
        transaction.delete(self.doc)
        if others:
            transaction.set(self.directory, others)
        else:
            transaction.delete(self.directory)


class GuestStorage:
    def __init__(
        self, db: firestore.AsyncClient, secret: str, profile: str = "", active=True
    ):
        self.db = db
        self.id = guest_id(secret)
        # False for a profile that is only saved in the background while another one is open.
        self.active = active
        self.guest = db.collection("guests").document(self.id)
        self.profile = self.guest.collection("profiles").document(profile or "default")
        self.chats = self.profile.collection("chats")
        self.old = Snapshot(db, secret, profile)

    async def profiles(self) -> list[dict]:
        """The profiles this guest created. The one everybody starts with is not listed."""
        rows, names = await asyncio.gather(
            self.guest.collection("profiles").select(["name"]).get(timeout=6),
            self.old.names(),
        )
        names |= {row.id: (row.to_dict() or {}).get("name") for row in rows}
        return [
            {"id": key, "name": name[:50]}
            for key, name in names.items()
            if re.fullmatch(r"[0-9a-f]{32}", key) and name and isinstance(name, str)
        ]

    async def read(self) -> dict:
        guest, profile = await asyncio.gather(
            self.guest.get(timeout=6), self.profile.get(timeout=6)
        )
        if not profile.exists:
            return {"revision": 0, "data": await self.old.read()}
        saved = profile.to_dict()
        settings = Settings.model_validate(saved)
        known = (guest.to_dict() or {}).get("active")
        if self.active and known != self.profile.id:
            await self.guest.set(self.used(settings.name), merge=True, timeout=6)
        # The revision came first, so a save in between is noticed later and never overwritten.
        lists = await asyncio.gather(
            *(self.profile.collection(kind).get(timeout=6) for kind in RECORDS)
        )
        data = settings.model_dump(exclude_none=True)
        for kind, rows in zip(RECORDS, lists):
            order = saved.get("order", {}).get(kind, [])
            place = {key: at for at, key in enumerate(order)}
            # A record someone added in the Firebase console goes first, as a new one does.
            rows = sorted(rows, key=lambda row: place.get(row.id, -1))
            found = [readable(RECORDS[kind], row, kind) for row in rows]
            data[kind] = [item for item in found if item]
        return {"revision": saved.get("revision", 0), "data": data}

    def used(self, name: str) -> dict:
        """What the guest's own document says: when they were here and which profile is open."""
        about = {"active": self.profile.id, "name": name} if self.active else {}
        return {**about, "updated": firestore.SERVER_TIMESTAMP}

    async def save(self, change: Save) -> dict:
        @firestore.async_transactional
        async def commit(transaction):
            found = await self.profile.get(transaction=transaction, timeout=6)
            saved = found.to_dict() or {}
            revision = saved.get("revision", 0)
            # Removing a profile that is gone already is no conflict.
            if revision != change.revision and (change.data or found.exists):
                if saved.get("save") == change.save:
                    return {"revision": revision}
                raise HTTPException(409)
            # A transaction has to read everything before it writes.
            others = None if found.exists else await self.old.others(transaction)
            if change.data:
                self.write(transaction, change, saved)
            else:
                await self.remove(transaction)
            if others is not None:
                self.old.remove(transaction, others)
            return {"revision": revision + 1 if change.data else 0}

        lock_key = (asyncio.get_running_loop(), self.profile.path)
        lock = _write_locks.setdefault(lock_key, asyncio.Lock())
        async with lock:
            return await commit(self.db.transaction())

    def write(self, transaction, change: Save, saved: dict):
        data, now = change.data, firestore.SERVER_TIMESTAMP
        for kind in RECORDS:
            records = self.profile.collection(kind)
            before = set(saved.get("order", {}).get(kind, []))
            for row in getattr(data, kind):
                known = row.id in before
                fields = row.model_dump(exclude={"id"}, exclude_none=not known)
                if known:
                    # Merging keeps the day it was first saved, so emptied fields go by name.
                    gone = firestore.DELETE_FIELD
                    fields = {k: gone if v is None else v for k, v in fields.items()}
                else:
                    fields["created"] = now
                fields["updated"] = now
                transaction.set(records.document(row.id), fields, merge=known)
            for key in getattr(data.removed, kind):
                transaction.delete(records.document(key))
        transaction.set(
            self.profile,
            {
                **data.model_dump(include={"name", "dark", "starter", "order"}),
                "counts": {kind: len(getattr(data.order, kind)) for kind in RECORDS},
                "revision": change.revision + 1,
                "save": change.save,
                "created": saved.get("created", now),
                "updated": now,
            },
        )
        transaction.set(self.guest, self.used(data.name), merge=True)

    async def remove(self, transaction):
        """Delete the profile with everything in it, and the guest with their last profile."""
        rows = []
        for kind in RECORDS:
            listing = self.profile.collection(kind).select([])
            rows += await listing.get(transaction=transaction, timeout=6)
        # Every chat with its messages, in one question however many there are.
        rows += await self.chats.recursive().select([]).get(timeout=6)
        siblings = self.guest.collection("profiles").select([]).limit(2)
        siblings = await siblings.get(transaction=transaction, timeout=6)
        for row in rows:
            transaction.delete(row.reference)
        transaction.delete(self.profile)
        if all(row.id == self.profile.id for row in siblings):
            transaction.delete(self.guest)
        else:
            gone = {"active": "", "name": "", "updated": firestore.SERVER_TIMESTAMP}
            transaction.set(self.guest, gone, merge=True)
