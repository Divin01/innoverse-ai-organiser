"""The small part that is not the model's job.

Nothing here decides what a task is, who owns it or when it is due. It gives the model a
calendar, tells it when a quote or a date does not add up, and applies the human's answers.
The model may stand by its reading. Then the reviewer sees a hint and the model's answer.
"""

import re
from datetime import date, timedelta

from .extraction import Action, Audit, Extraction, NoteInput, State
from .meeting import exact, get_turns, locate
from .reference import long_day
from .timing import resolve_due, weekday_clash

ORIGIN = {
    "auto": "Only today's date. Nobody checked it. Work out the real day from the note.",
    "selected": "Picked by the human before you read the note. It may be a slip.",
    "confirmed": "Confirmed by the human after you raised it. Accept it.",
    None: "Given with the note. Accept it.",
}


def describe(note: NoteInput, worked_out: str = "") -> dict:
    """The note, and a calendar to read dates from instead of calculating them."""
    monday = note.date - timedelta(days=note.date.weekday())
    weeks = [monday + timedelta(weeks=i) for i in range(-1, 9)]
    return {
        "text": note.text,
        "meeting": {
            "day": f"{long_day(note.date)} ({note.date.isoformat()})",
            "time": note.time,
            "origin": f"You worked this day out yourself: {worked_out} Doubt it once more."
            if worked_out
            else ORIGIN[note.reference],
        },
        "calendar": [
            " ".join(
                f"{day:%a} {day.isoformat()}"
                for day in (start + timedelta(days=i) for i in range(7))
            )
            for start in weeks
        ],
    }


def valid_day(value: str | None) -> str:
    try:
        return date.fromisoformat(value).isoformat() if value else ""
    except ValueError:
        return ""


def valid_time(value: str | None) -> str:
    return value if value and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value) else ""


def facts(task: Action, note: NoteInput, said: list[str]) -> list[tuple[str, str]]:
    """What does not add up, worded for the model and for the reviewer."""
    found = []
    corpus = "\n".join([note.text, *said])
    if not exact(note.text, task.excerpt):
        found.append(
            (
                "The excerpt is not in the note word for word. Copy it exactly.",
                "Mira couldn’t quote the exact words for this. Check the note.",
            )
        )
    owner = task.owner or ""
    if (
        owner
        and not task.settled.get("owner")
        and owner.split()[0].casefold() not in corpus.casefold()
    ):
        found.append(
            (f"{owner} is not named in the note.", "This name isn’t in the note.")
        )
    if task.settled.get("deadline"):
        return found
    day = valid_day(task.date)
    if task.date and not day:
        found.append((f"{task.date} is not a real YYYY-MM-DD date.", ""))
    if task.time and not valid_time(task.time):
        found.append((f"{task.time} is not a 24-hour HH:MM time.", ""))
    if not task.due:
        if day:
            found.append(
                (
                    f"You answered {day} but due is null. Which words set that deadline?",
                    "Check this deadline in the original note.",
                )
            )
        return found
    if not exact(corpus, task.due):
        found.append(
            (
                f'"{task.due}" is not in the note word for word. Copy the exact timing words.',
                "Check this deadline in the original note." if day else "",
            )
        )
    clash = weekday_clash(task.due, note.date)
    read, clock = resolve_due(task.due, task.due, note.date, note.time)
    if clash:
        named, meant = (long_day(date.fromisoformat(d)) for d in clash)
        found.append(
            (
                f'"{task.due}" names a weekday and a date that differ. The date is {named}. The nearest such weekday is {meant}. What did they mean?',
                f"The weekday and date in “{task.due}” don’t match.",
            )
        )
    elif read and read != day:
        counted = long_day(date.fromisoformat(read))
        found.append(
            (
                f'Counted from {long_day(note.date)}, "{task.due}" is {counted} ({read}). You answered {day or "null"}. Which is right here?',
                f"“{task.due}” could {'also ' if day else ''}mean {counted}. Check the date.",
            )
        )
    if clock and read == day and clock != (task.time or ""):
        found.append((f'"{task.due}" gives {clock}, you answered {task.time}.', ""))
    if not day and not clash and not read:
        found.append(("", f"“{task.due}” has no exact date."))
    return found


def objections(draft: Extraction, note: NoteInput, said: list[str]) -> list[dict]:
    return [
        {"index": index, "problem": problem}
        for index, task in enumerate(draft.tasks)
        for problem, _ in facts(task, note, said)
        if problem
    ]


def finish(
    draft: Extraction,
    audit: Audit,
    note: NoteInput,
    said: list[str] | None = None,
    *,
    ask: bool = True,
    mode: str | None = None,
) -> dict:
    """Lay out the model's decisions for review. The human's answers always win."""
    said = said or []
    turns = get_turns(note.text)
    tasks, actions = [], []
    seen = set()
    for task in draft.tasks:
        excerpt = exact(note.text, task.excerpt)
        owner = task.settled.get("owner") or task.owner or ""
        day = valid_day(task.settled.get("deadline")) or valid_day(task.date)
        clock = valid_time(task.time) if day else ""
        key = (task.title.casefold(), owner.casefold(), day, clock)
        if key in seen:
            continue
        seen.add(key)
        turn = locate(note.text, excerpt, turns) if excerpt else None
        question = task.ask if ask and task.ask else None
        if question and question.field in task.settled:
            question = None
        if question and question.field == "deadline":
            days = [d for option in question.options if (d := valid_day(option))]
            question = question.model_copy(update={"options": days})
        checks = [hint for _, hint in facts(task, note, said) if hint]
        tasks.append(
            {
                "title": task.title,
                "speaker": turn.speaker if turn else "",
                "timestamp": turn.time if turn else "",
                "excerpt": excerpt,
                "owner": owner,
                "date": day,
                **({"time": clock} if clock else {}),
                "check": " ".join(checks)[:240],
                **({"why": task.why} if task.why else {}),
                **({"ask": [question.model_dump()]} if question else {}),
            }
        )
        actions.append(task)
    order = sorted(
        range(len(tasks)),
        key=lambda i: note.text.find(tasks[i]["excerpt"]) if tasks[i]["excerpt"] else 0,
    )
    quotes = [q for raw in audit.highlights if (q := exact(note.text, raw))]
    result = {
        "title": draft.title,
        "summary": draft.summary,
        "tasks": [tasks[i] for i in order],
        "referenceDate": note.date.isoformat(),
        "referenceTime": note.time or "",
        "people": list(dict.fromkeys(t.speaker for t in turns if t.speaker))[:24],
        "project": audit.project
        if audit.project and exact(note.text, audit.project)
        else "",
        "highlights": [q for q in dict.fromkeys(quotes) if len(q) <= 220][:3],
        **({"mode": mode} if mode else {}),
    }
    if audit.insights:
        result["insights"] = [
            {**item.model_dump(), "excerpt": quote}
            for item in audit.insights
            if (quote := exact(note.text, item.excerpt)) and len(quote) <= 400
        ]
    return hold(result, [actions[i] for i in order], audit, said, mode)


def hold(result, actions, audit, said=(), mode=None) -> dict:
    """If something is left to ask, attach what a resumed analysis needs."""
    if any(task.get("ask") for task in result["tasks"]):
        keep = {"revisions": [], "missed": [], "reflection": [], "summary": None}
        keep["meeting_day"] = None
        result["state"] = State(
            draft=Extraction(
                title=result["title"], summary=result["summary"], tasks=actions
            ),
            audit=audit.model_copy(update=keep),
            said=list(said),
            mode=mode,
        ).model_dump(mode="json")
    return result
