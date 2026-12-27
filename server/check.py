"""Ask every connected model to do real work, one by one, and show which would answer today.

Run "npm run check:ai" with the virtual environment active. It sends one invented note and one
request for the assistant to each route, which costs a few cents in total.
"""

import asyncio
import logging
import sys
from time import monotonic

from . import main  # noqa: F401 - loads .env.local the way the service does
from .mira import usage
from .mira.agent import DEFAULT_MODEL, analyse
from .mira.assistant import Question, respond
from .mira.extraction import NoteInput
from .mira.relay import Relay, connect

NOTE = NoteInput(
    text="Priya: Morning all. Sam, can you send Leo the budget?\n"
    "Sam: Yes, by Wednesday.\n"
    "Priya: Actually Leo is away until Thursday, so Friday is fine.\n"
    "Sam: Friday it is. Somebody still has to book the room, no idea who.",
    date="2027-01-05",
    reference="confirmed",
)
TASK = {"id": "a", "title": "Book venue", "owner": "Aya", "date": "2027-01-05", "projectId": "", "pinned": False, "completed": ""}  # fmt: skip
REQUEST = Question.model_validate(
    {
        "question": "Move the venue to Friday and give it to Leo",
        "now": "2027-01-06 10:00",
        "view": {"screen": "My tasks", "items": ["a"]},
        "workspace": {"dark": False, "projects": [], "notes": [], "tasks": [TASK]},
    }
)


REASONS = {
    "401": "the key is wrong",
    "402": "the account has no credit",
    "429": "too many requests",
}


def note_right(event) -> bool:
    found = {(t["owner"], t["date"]) for t in event["draft"]["tasks"]}
    return found == {("Sam", "2027-01-08"), ("", "")}


def request_right(event) -> bool:
    fields = [c["fields"] for c in event["changes"]]
    return fields == [{"owner": "Leo", "date": "2027-01-08"}]


async def attempt(steps, right) -> tuple[bool, str]:
    started = monotonic()
    with usage.request("check") as calls:
        events = [event async for event in steps]
    final = events[-1]
    seconds = monotonic() - started
    if final.get("local") or final.get("draft", {}).get("mode") == "extractive":
        return False, "no answer"
    good = final["type"] == "result" and right(final)
    cost = sum(c["cost"] for c in calls)
    return good, f"{'right' if good else 'WRONG'} in {seconds:.0f}s, ${cost:.4f}"


async def examine(route) -> tuple[bool, str]:
    alone = Relay([route])
    note, first = await attempt(analyse(alone, DEFAULT_MODEL, NOTE), note_right)
    chat, second = await attempt(respond(alone, DEFAULT_MODEL, REQUEST), request_right)
    reason = REASONS.get(route.problem, route.problem)
    trouble = f" (last problem: {reason})" if reason else ""
    return note and chat, f"notes {first}; Ask Mira {second}{trouble}"


async def check() -> int:
    relay = connect()
    if not relay:
        print("No key found. Add DEEPSEEK_API_KEY to .env.local.")
        return 1
    try:
        results = await asyncio.gather(*map(examine, relay.routes))
    finally:
        await relay.aclose()
    for route, (good, text) in zip(relay.routes, results):
        print(f"{'OK  ' if good else 'FAIL'} {route.name}: {text}")
    working = sum(good for good, _ in results)
    print(f"{working} of {len(results)} routes can do the whole job right now.")
    return 0 if results[0][0] and working > 1 else 1


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    sys.exit(asyncio.run(check()))
