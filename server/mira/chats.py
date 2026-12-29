"""Past chats with Mira, stored in Firestore under their profile.

chats/{chat}              title and times for the list of chats
  messages/{message}      question, answer, plan and outcome

Ids start with the UTC time of their creation, such as 20261228-140511123-3fa4b2, so messages are
returned in order. Each save is atomic.
"""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import HTTPException
from google.cloud import firestore
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from .extraction import clip
from .storage import GuestStorage, readable

PAGE = 40
Key = Annotated[str, Field(pattern=r"^\d{8}-\d{9}-[0-9a-f]{6}$")]


class Source(BaseModel):
    """A record that an answer refers to. The title is stored in case the record is deleted."""

    kind: Literal["task", "note"]
    id: str = Field(max_length=80)
    title: Annotated[str, clip(300)] = ""


class File(BaseModel):
    note: str = Field(max_length=80)
    format: Literal["pdf", "copy"]


class Step(BaseModel):
    """One step of a plan as it was displayed."""

    kind: Literal["add", "edit", "delete"]
    label: Annotated[str, clip(60)]
    title: Annotated[str, clip(400)]
    lines: Annotated[list[Annotated[str, clip(4000)]], clip(20)] = []


class Message(BaseModel):
    """One question with its answer and the outcome of its plan."""

    at: AwareDatetime
    page: Annotated[str, clip(160)] = ""
    question: str = Field(max_length=20_000)
    answer: Annotated[str, clip(2000)]
    status: Literal[
        "", "waiting", "applied", "dismissed", "undone", "stale", "replaced"
    ] = ""
    # Whether the answer was created without a model.
    local: bool = False
    items: Annotated[list[Source], clip(8)] = []
    changes: Annotated[list[Step], clip(500)] = []
    files: Annotated[list[File], clip(6)] = []


class Chat(BaseModel):
    title: Annotated[str, clip(120)]
    created: AwareDatetime
    total: int = Field(ge=1, le=10_000)


class Listed(Chat):
    updated: AwareDatetime


class Conversation(Chat):
    """One save of a chat, with its new and changed messages."""

    model_config = ConfigDict(extra="forbid")
    messages: dict[Key, Message] = Field(min_length=1, max_length=200)


class Chats:
    def __init__(self, storage: GuestStorage):
        self.db, self.chats = storage.db, storage.chats

    async def recent(self, before: datetime | None = None) -> dict:
        """Return one page of chats, most recently used first."""
        query = self.chats.order_by("updated", direction=firestore.Query.DESCENDING)
        if before:
            query = query.start_after({"updated": before})
        # One extra row shows whether there is another page.
        rows = await query.limit(PAGE + 1).get(timeout=6)
        found = [readable(Listed, row, "chats") for row in rows[:PAGE]]
        return {"chats": [chat for chat in found if chat], "more": len(rows) > PAGE}

    async def read(self, chat: str) -> dict:
        rows = await self.chats.document(chat).collection("messages").get(timeout=6)
        found = [readable(Message, row, "messages") for row in rows]
        messages = [message for message in found if message]
        if not messages:
            raise HTTPException(404)
        return {"messages": messages}

    async def save(self, chat: str, change: Conversation) -> dict:
        head, batch = self.chats.document(chat), self.db.batch()
        about = change.model_dump(exclude={"messages"})
        batch.set(head, {**about, "updated": firestore.SERVER_TIMESTAMP})
        for key, message in change.messages.items():
            fields = message.model_dump(exclude_defaults=True)
            batch.set(head.collection("messages").document(key), fields)
        await batch.commit(timeout=6)
        return {"saved": len(change.messages)}

    async def delete(self, chat: str = "") -> dict:
        """Delete one chat or all chats of the profile, including their messages."""
        batch, below = self.db.batch(), self.chats.recursive()
        if chat:
            head = self.chats.document(chat)
            batch.delete(head)
            below = head.collection("messages")
        # An empty selection returns the references without the contents.
        for row in await below.select([]).get(timeout=6):
            batch.delete(row.reference)
        await batch.commit(timeout=6)
        return {"deleted": True}
