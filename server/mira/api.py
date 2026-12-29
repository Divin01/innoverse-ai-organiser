"""HTTP routes for note analysis, Ask Mira, exports and saved workspaces."""

import asyncio
import logging
import os
import secrets
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path
from time import monotonic
from typing import Annotated

from cryptography.fernet import InvalidToken
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response, StreamingResponse
from google.api_core.exceptions import GoogleAPICallError, RetryError
from google.auth.exceptions import GoogleAuthError
from pydantic import AwareDatetime

from .agent import DEFAULT_MODEL, analyse, encode, resume
from .assistant import Question, respond
from .chats import Chats, Conversation
from .chats import Key as ChatKey
from .documents import Document, render
from .extraction import NoteInput, Reply
from .firebase import Firebase
from .relay import connect
from .storage import GuestStorage, Save
from .usage import request as counted
from .usage import show as show_usage

if not os.getenv("VERCEL"):
    load_dotenv(
        Path(__file__).resolve().parents[2] / ".env.local", encoding="utf-8-sig"
    )
log = logging.getLogger(__name__)
private = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}


async def internal_only(request: Request):
    expected = os.getenv("MIRA_INTERNAL_KEY")
    supplied = request.headers.get("x-mira-service", "").encode()
    if (os.getenv("VERCEL") or expected) and (
        not expected or not secrets.compare_digest(supplied, expected.encode())
    ):
        raise HTTPException(403)
    if identity := app.state.firebase.identity:
        identity.token = request.headers.get("x-vercel-oidc-token") or os.getenv(
            "VERCEL_OIDC_TOKEN", ""
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    show_usage()
    app.state.client = connect()
    app.state.model = os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
    app.state.limiter = asyncio.Semaphore(6)
    app.state.requests = deque()
    app.state.firebase = Firebase()
    try:
        yield
    finally:
        if app.state.client:
            await app.state.client.aclose()
        app.state.firebase.close()


app = FastAPI(
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    dependencies=[Depends(internal_only)],
)


@app.exception_handler(RequestValidationError)
async def invalid_input(request: Request, exc: RequestValidationError):
    return JSONResponse({"error": "Invalid input"}, status_code=422, headers=private)


@app.get("/health")
async def health():
    relay = app.state.client
    return {
        "service": "mira-agent",
        # Routes are paused after a failure, so this shows whether a model is available now.
        "cloudAnalysis": bool(relay) and any(r.ready for r in relay.routes),
        "models": {r.name: r.ready for r in relay.routes} if relay else {},
        "extractiveAnalysis": True,
        "firestore": app.state.firebase.store is not None,
    }


@app.post("/export")
def export_note(note: Document):
    return Response(render(note), media_type="application/pdf", headers=private)


def limit_analysis():
    # Rate limit per process for the public routes.
    recent = app.state.requests
    now = monotonic()
    while recent and recent[0] <= now - 60:
        recent.popleft()
    if len(recent) >= 30 or app.state.limiter.locked():
        raise HTTPException(429, headers={"Retry-After": "60"})
    recent.append(now)


@app.post("/assistant")
async def assistant(question: Question, request: Request):
    limit_analysis()
    if app.state.firebase.store is None:
        question.sync = "unavailable"
    return stream(
        request, "ask mira", respond(app.state.client, app.state.model, question)
    )


def stream(request: Request, name: str, steps):
    async def events():
        async with app.state.limiter:
            with counted(name):
                async for event in steps:
                    if await request.is_disconnected():
                        break
                    yield encode(event)

    return StreamingResponse(
        events(), media_type="application/x-ndjson", headers=private
    )


@app.post("/organise")
async def organise(note: NoteInput, request: Request):
    limit_analysis()
    return stream(request, "organise", analyse(app.state.client, app.state.model, note))


@app.post("/organise/resume")
async def resume_organise(reply: Reply, request: Request):
    """Continue an analysis with the reviewer's answers."""
    if any(answer.task >= len(reply.state.draft.tasks) for answer in reply.answers):
        raise HTTPException(422)
    limit_analysis()
    return stream(
        request, "organise answers", resume(app.state.client, app.state.model, reply)
    )


Guest = Annotated[str, Header(alias="X-Mira-Guest", pattern=r"^[0-9a-f]{64}$")]
Profile = Annotated[
    str | None, Header(alias="X-Mira-Profile", pattern=r"^[0-9a-f]{32}$")
]


def saved_work(
    guest: Guest,
    profile: Profile = None,
    background: Annotated[bool, Header(alias="X-Mira-Background")] = False,
) -> GuestStorage | None:
    store = app.state.firebase.store
    return store and GuestStorage(store, guest, profile or "", active=not background)


Storage = Annotated[GuestStorage | None, Depends(saved_work)]


@asynccontextmanager
async def firestore():
    """Limit database calls to ten seconds. Only the type of a failure is logged."""
    try:
        async with asyncio.timeout(10):
            yield
    except (
        GoogleAuthError,
        GoogleAPICallError,
        RetryError,
        InvalidToken,
        TimeoutError,
        ValueError,
        KeyError,
    ) as exc:
        log.warning("Firestore failed (%s)", type(exc).__name__)
        raise HTTPException(503) from None


@app.get("/workspace")
async def read_workspace(storage: Storage):
    if storage is None:
        return {"enabled": False}
    async with firestore():
        saved, profiles = await asyncio.gather(storage.read(), storage.profiles())
    return {"enabled": True, "guest": storage.id, **saved, "profiles": profiles}


@app.put("/workspace")
async def save_workspace(storage: Storage, change: Save):
    if storage is None:
        raise HTTPException(503)
    async with firestore():
        return await storage.save(change)


def past_chats(storage: Storage) -> Chats:
    if storage is None:
        raise HTTPException(503)
    return Chats(storage)


PastChats = Annotated[Chats, Depends(past_chats)]


@app.get("/workspace/chats")
async def list_chats(chats: PastChats, before: AwareDatetime | None = None):
    async with firestore():
        return await chats.recent(before)


@app.delete("/workspace/chats")
async def delete_chats(chats: PastChats):
    async with firestore():
        return await chats.delete()


@app.get("/workspace/chats/{chat}")
async def read_chat(chats: PastChats, chat: ChatKey):
    async with firestore():
        return await chats.read(chat)


@app.put("/workspace/chats/{chat}")
async def save_chat(chats: PastChats, chat: ChatKey, change: Conversation):
    async with firestore():
        return await chats.save(chat, change)


@app.delete("/workspace/chats/{chat}")
async def delete_chat(chats: PastChats, chat: ChatKey):
    async with firestore():
        return await chats.delete(chat)
