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
from google.auth import identity_pool
from google.auth.exceptions import GoogleAuthError
from google.cloud import firestore

from .agent import DEFAULT_MODEL, analyse, encode, resume
from .assistant import Question, respond
from .documents import Document, render
from .extraction import NoteInput, Reply
from .relay import connect
from .storage import GuestStorage, Write
from .usage import request as counted
from .usage import show as show_usage

if not os.getenv("VERCEL"):
    load_dotenv(
        Path(__file__).resolve().parents[2] / ".env.local", encoding="utf-8-sig"
    )
log = logging.getLogger(__name__)
private = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}


class VercelIdentity(identity_pool.SubjectTokenSupplier):
    token = ""

    def get_subject_token(self, context, request):
        if not self.token:
            raise GoogleAuthError("Workload identity unavailable")
        return self.token


async def internal_only(request: Request):
    expected = os.getenv("MIRA_INTERNAL_KEY")
    supplied = request.headers.get("x-mira-service", "").encode()
    if (os.getenv("VERCEL") or expected) and (
        not expected or not secrets.compare_digest(supplied, expected.encode())
    ):
        raise HTTPException(403)
    if app.state.identity:
        app.state.identity.token = request.headers.get(
            "x-vercel-oidc-token"
        ) or os.getenv("VERCEL_OIDC_TOKEN", "")


@asynccontextmanager
async def lifespan(app: FastAPI):
    show_usage()
    app.state.client = connect()
    app.state.model = os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
    app.state.limiter = asyncio.Semaphore(6)
    app.state.requests = deque()
    app.state.db = None
    app.state.identity = None
    if (
        os.getenv("FIRESTORE_PROJECT_ID")
        or os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
        or os.getenv("FIRESTORE_EMULATOR_HOST")
    ):
        try:
            provider = os.getenv("MIRA_WIF_PROVIDER")
            credentials = None
            if provider:
                app.state.identity = VercelIdentity()
                credentials = identity_pool.Credentials(
                    audience="//iam.googleapis.com/" + provider,
                    subject_token_type="urn:ietf:params:oauth:token-type:jwt",
                    subject_token_supplier=app.state.identity,
                    scopes=["https://www.googleapis.com/auth/datastore"],
                )
            app.state.db = firestore.AsyncClient(
                project=os.getenv("FIRESTORE_PROJECT_ID", "mira-c5664"),
                credentials=credentials,
            )
        except (GoogleAuthError, OSError, ValueError) as exc:
            log.warning(
                "Firestore unavailable (%s). Browser storage remains active.",
                type(exc).__name__,
            )
    try:
        yield
    finally:
        if app.state.client:
            await app.state.client.aclose()
        if app.state.db:
            app.state.db.close()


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
        # A route rests after a failure, so this says whether a model can answer right now.
        "cloudAnalysis": bool(relay) and any(r.ready for r in relay.routes),
        "models": {r.name: r.ready for r in relay.routes} if relay else {},
        "extractiveAnalysis": True,
        "firestore": app.state.db is not None,
    }


@app.post("/export")
def export_note(note: Document):
    return Response(render(note), media_type="application/pdf", headers=private)


def limit_analysis():
    # Per-process backstop for this public, sign-in-free workflow.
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
    if app.state.db is None:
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
    """Continue a paused analysis with the human's answers."""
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


async def workspace(guest: str, profile: str, change: Write | None = None):
    if app.state.db is None:
        return JSONResponse({"enabled": False}, status_code=503, headers=private)
    storage = GuestStorage(app.state.db, guest, profile)
    try:
        async with asyncio.timeout(10):
            if change:
                return await storage.save(change)
            snapshot, profiles = await asyncio.gather(
                storage.read(), storage.profiles()
            )
            return {**snapshot, "profiles": profiles}
    except HTTPException:
        raise
    except (
        GoogleAuthError,
        GoogleAPICallError,
        RetryError,
        InvalidToken,
        TimeoutError,
        ValueError,
        KeyError,
    ) as exc:
        log.warning("Firestore operation failed (%s)", type(exc).__name__)
        raise HTTPException(503) from None


@app.get("/workspace")
async def read(guest: Guest, profile: Profile = None):
    return await workspace(guest, profile or "")


@app.put("/workspace")
async def write(guest: Guest, change: Write, profile: Profile = None):
    return await workspace(guest, profile or "", change)
