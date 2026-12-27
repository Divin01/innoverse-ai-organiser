"""The small part that is not the model's job.

Nothing here decides what a task is, who owns it or when it is due. It gives the model a
calendar, tells it when a quote or a date does not add up, and applies the human's answers.
The model may stand by its reading. Then the reviewer sees a hint and the model's answer.

One thing is not left to judgement. "Tuesday, 14 January" cannot be right when the 14th is a
Thursday, so the model either quotes the words that settle it or the human is asked.
"""

import re
from datetime import date, timedelta
from itertools import groupby

from .extraction import (
    Action,
    Audit,
    Extraction,
    MeetingDay,
    NoteInput,
    State,
)
from .meeting import exact, get_turns, locate
from .reference import long_day
from .timing import nearest, resolve_due, weekday_clash

ORIGIN = {
    "auto": "Only the day it was pasted. Nobody checked it. Work out the real day from the note.",
    "selected": "Picked by the human before you read the note. It may be a slip.",
    "confirmed": "Confirmed by the human. It is certain.",
    None: "Given with the note. Accept it.",
}


def calendar(start: date, weeks: int) -> list[str]:
    """One line per week, such as "2027-01 Mon 4 Tue 5 Wed 6". The weekday stands next to every
    day, and the year and month are only written where they change."""
    return [
        " ".join(
            f"{month} " + " ".join(f"{day:%a} {day.day}" for day in days)
            for month, days in groupby(
                (start + timedelta(weeks=week, days=n) for n in range(7)),
                lambda day: f"{day:%Y-%m}",
            )
        )
        for week in range(weeks)
    ]


def describe(
    note: NoteInput, found: MeetingDay | None = None, given: NoteInput | None = None
) -> dict:
    """The note, and a calendar to read dates from instead of calculating them."""
    first = note.date - timedelta(days=note.date.weekday(), weeks=13)
    last = first + timedelta(weeks=31)
    # Old transcripts and distant deadlines fall outside those weeks.
    month = note.date.year * 12 + note.date.month - 1
    months = [date(m // 12, m % 12 + 1, 1) for m in range(month - 24, month + 25)]
    rest = groupby(
        (day for day in months if not first <= day < last), lambda day: day.year
    )
    origin = ORIGIN[note.reference]
    if found and note.reference in {"auto", "selected"}:
        others = [d for d in map(valid_day, found.options) if d]
        origin = (
            f"You worked this out yourself: {found.why} "
            + (f"You could not rule out {', '.join(others)}. " if others else "")
            + (
                f"The human had picked {long_day(given.date)}. "
                if given and note.reference == "selected"
                else ""
            )
            + "Doubt it once more."
        )
    # What stays the same between rereads comes first. The provider charges a fraction for an
    # opening it has just seen, so "meeting", which can change, belongs after the note.
    return {
        "text": note.text,
        "calendar": calendar(first, 31),
        "other months start on": "; ".join(
            f"{year}: " + ", ".join(f"{day:%b} {day:%a}" for day in days)
            for year, days in rest
        ),
        "meeting": {
            "day": f"{long_day(note.date)} ({note.date.isoformat()})",
            "time": note.time,
            "origin": origin,
        },
    }


def valid_day(value: str | None) -> str:
    try:
        return date.fromisoformat(value).isoformat() if value else ""
    except ValueError:
        return ""


def valid_time(value: str | None) -> str:
    return value if value and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value) else ""


def contradiction(task: Action, note: NoteInput) -> list[str]:
    """The date they named, then the nearest day that is the weekday they named."""
    if task.settled.get("deadline"):
        return []
    named = task.named
    if named and (day := valid_day(named.date)):
        other = nearest(date.fromisoformat(day), named.weekday.casefold())
        return [day, other] if other != day else []
    return weekday_clash(task.due or "", note.date)


def proven(task: Action, corpus: str) -> bool:
    """Whether the model quoted other words that settle it, not the contradiction itself."""
    proof = exact(corpus, task.named.proof or "") if task.named else ""
    return len(proof.split()) > 1 and not exact(proof, task.due or "")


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
    clash = contradiction(task, note)
    read, clock = resolve_due(task.due, task.due, note.date, note.time)
    if clash:
        named, meant = (long_day(date.fromisoformat(d)) for d in clash)
        found.append(
            (
                f'"{task.due}" contradicts itself. The date is {named}. The nearest such weekday is {meant}. Being likelier does not settle it. Copy other words from the note that do into proof, or keep one question in ask.',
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


def day_doubt(day: MeetingDay | None) -> str:
    """The days left by the clues, if the model's own answer is not the same."""
    sets = [{d for d in map(valid_day, c.days) if d} for c in day.clues] if day else []
    if not sets:
        return ""
    left, answer = (
        ", ".join(sorted(days)) or "no day"
        for days in (set.intersection(*sets), {day.date, *day.options})
    )
    return (
        ""
        if left == answer
        else f"The days in your clues leave {left} when taken together. You answered {answer}. Check each clue again, then the answer."
    )


def objections(draft: Extraction, note: NoteInput, said: list[str]) -> list[dict]:
    found = [
        {"index": index, "problem": problem}
        for index, task in enumerate(draft.tasks)
        for problem, _ in facts(task, note, said)
        if problem
    ]
    if draft.meeting_day and not draft.meeting_day.known:
        # The human already gets this question once, with the days to choose from.
        found += [
            {
                "index": index,
                "problem": "If this ask is really about which day the meeting was, set it to null and keep the date for the likeliest day. meeting_day already asks that.",
            }
            for index, task in enumerate(draft.tasks)
            if task.ask
            and task.ask.field == "deadline"
            and not contradiction(task, note)
        ]
    if problem := day_doubt(draft.meeting_day):
        found.append({"index": "meeting_day", "problem": problem})
    if not draft.summary:
        problem = "The summary is empty. Write it: 1-3 factual sentences about the whole note."
        found.append({"index": "summary", "problem": problem})
    return found


def questions(task: Action, note: NoteInput, said: list[str]) -> list[dict]:
    """The model's question, plus one for a contradiction it passed over without proof."""
    asked = task.ask if task.ask and task.ask.field not in task.settled else None
    result = []
    if asked:
        options = asked.options
        if asked.field == "deadline":
            options = [d for option in options if (d := valid_day(option))]
        result.append(asked.model_copy(update={"options": options}).model_dump())
    clash = contradiction(task, note)
    if (
        clash
        and not (asked and asked.field == "deadline")
        and "deadline" not in task.settled
        and not proven(task, "\n".join([note.text, *said]))
    ):
        first, second = (long_day(date.fromisoformat(d)) for d in clash)
        result.append(
            {
                "field": "deadline",
                "question": f"Is this due on {first} or {second}?",
                "why": f"The note says “{task.due}”, but that date is a {first.split()[0]}.",
                "options": clash,
            }
        )
    return result


def meeting(
    draft: Extraction, note: NoteInput, given: NoteInput | None, ask: bool
) -> dict:
    """How the day was worked out, and whether the human still has to pick it."""
    found = draft.meeting_day
    if not found or valid_day(found.date) != note.date.isoformat():
        return {}
    result = {"why": found.why}
    picked = given.date if given and note.reference == "selected" else note.date
    # Two days that lead to the same deadlines are not worth a question.
    open_day = note.reference == "auto" and not found.known and found.decides
    if ask and (open_day or picked != note.date):
        days = [note.date.isoformat(), *map(valid_day, found.options)]
        if picked != note.date:
            days.insert(1, picked.isoformat())
            result["why"] = (
                f"You chose {long_day(picked)}, but the note points to {long_day(note.date)}. {found.why}"
            )
        result["options"] = list(dict.fromkeys(filter(None, days)))[:4]
        if found.decides:
            result["decides"] = found.decides
    return {"meeting": result}


def finish(
    draft: Extraction,
    audit: Audit,
    note: NoteInput,
    said: list[str] | None = None,
    *,
    given: NoteInput | None = None,
    ask: bool = True,
    mode: str | None = None,
    checked: bool = True,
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
        asks = questions(task, note, said) if ask else []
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
                **({"ask": asks} if asks else {}),
            }
        )
        actions.append(task)
    order = sorted(
        range(len(tasks)),
        key=lambda i: note.text.find(tasks[i]["excerpt"]) if tasks[i]["excerpt"] else 0,
    )
    insights = [
        {**item.model_dump(), "excerpt": quote}
        for item in audit.insights
        if (quote := exact(note.text, item.excerpt)) and len(quote) <= 400
    ]
    # Both list the key points, so a note with insights would repeat itself.
    quotes = [q for raw in audit.highlights if (q := exact(note.text, raw))]
    highlights = [q for q in dict.fromkeys(quotes) if len(q) <= 220 and not insights]
    result = {
        "title": draft.title,
        # It is the first thing people read. The model's key points stand in for a missing one.
        "summary": draft.summary
        or " ".join(item["text"] for item in insights[:2])
        or draft.title,
        "tasks": [tasks[i] for i in order],
        "referenceDate": note.date.isoformat(),
        "referenceTime": note.time or "",
        **meeting(draft, note, given, ask),
        "people": list(dict.fromkeys(t.speaker for t in turns if t.speaker))[:24],
        "project": audit.project
        if audit.project and exact(note.text, audit.project)
        else "",
        "highlights": highlights[:3],
        **({"insights": insights} if insights else {}),
        **({"mode": mode} if mode else {}),
        **({} if checked else {"unchecked": True}),
    }
    return hold(result, [actions[i] for i in order], audit, said, mode, draft)


def hold(result, actions, audit, said=(), mode=None, draft=None) -> dict:
    """Attach what a resumed analysis needs. Rules alone only resume for an answer."""
    if not mode or any(task.get("ask") for task in result["tasks"]):
        keep = {"revisions": [], "missed": [], "reflection": [], "summary": None}
        keep["meeting_day"] = None
        result["state"] = State(
            draft=Extraction(
                title=result["title"],
                summary=result["summary"],
                tasks=actions,
                meeting_day=draft.meeting_day if draft else None,
            ),
            audit=audit.model_copy(update=keep),
            day=result["referenceDate"],
            said=list(said),
            mode=mode,
        ).model_dump(mode="json")
    return result
