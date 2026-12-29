"""Determine the date of a meeting by rule if no model is available."""

import re
from datetime import date, timedelta

from .extraction import NoteInput
from .meeting import get_turns
from .timing import DATED, NAMED, WEEKDAY, WEEKDAYS, deadline

HEADING = re.compile(
    r"\b(?:sync|standup|meeting|transcript|minutes|call|notes|catch[- ]?up|review|workshop)\b",
    re.IGNORECASE,
)
DATE_FIELD = re.compile(
    r"^(?:(?:meeting|note|session|call) )?(?:date|held on|recorded on)\s*[:=-]?\s*",
    re.IGNORECASE,
)
RELATIVE = re.compile(
    rf"\b(?:today|tonight|tomorrow|{WEEKDAY}|{NAMED}|in \w+ (?:days?|weeks?|hours?|hrs?|minutes?|mins?))\b",
    re.IGNORECASE,
)

# Shown to the reviewer if nothing in the note tells the day.
UNDATED = "The note doesn’t say which day it was."


def heading_dates(note: NoteInput) -> list[str]:
    """Find dates in headings and metadata. Dates in the discussion are ignored."""
    days = []
    for line in note.text.splitlines()[:5]:
        line = line.strip(" \t#*")
        if not line:
            continue
        if len(line) > 210 or re.match(r"^\[?\d+:\d\d", line):
            break
        for match in re.finditer(rf"\b{DATED}\b", line, re.IGNORECASE):
            prefix = line[: match.start()].strip()
            metadata = DATE_FIELD.fullmatch(prefix) or not prefix
            heading = (
                HEADING.search(prefix)
                and re.search(
                    r"(?i)(?:[([|:—–-]|meeting|standup|sync|minutes|transcript|notes|workshop|held on)$",
                    prefix,
                )
                and not re.search(
                    r"(?i)\b(?:due|deadline|book|send|before|by|scheduled for|launch date|will|should|must|need to)\b",
                    prefix,
                )
            )
            if not (metadata or heading):
                continue
            day = deadline(match[0], note.date)
            if day and day not in days:
                days.append(day)
    return days


# Phrases that tie a relative day to a calendar date also date the meeting itself.
TIED = re.compile(
    rf"\b(?P<lead>next week|this|today|tomorrow|yesterday),?\s+(?:(?P<weekday>{WEEKDAY}),?\s+)?(?:the\s+)?(?P<day>{DATED}|{NAMED})\b|"
    rf"\b(?P<after>{WEEKDAY}) next week,?\s+(?:the\s+)?(?P<then>{DATED}|{NAMED})\b",
    re.IGNORECASE,
)


def long_day(day: date) -> str:
    return f"{day:%A} {day.day} {day:%B %Y}"


def spoken(day: date, lies: str) -> tuple[date, date]:
    """Return the first and last day on which somebody can call a date "next week", for example."""
    monday = day - timedelta(days=day.weekday())
    weeks = {"last week": 1, "this week": 0, "next week": -1}
    if lies in weeks:
        first = monday + timedelta(weeks=weeks[lies])
        return first, first + timedelta(days=6)
    then = day + timedelta(days={"yesterday": 1, "today": 0, "tomorrow": -1}[lies])
    return then, then


def meeting_window(note: NoteInput) -> tuple[date, date, re.Match] | None:
    """Return the period in which the meeting took place, derived from phrases with dates.

    For example, "next week Friday, 15 January" places the meeting in the week before.
    """
    window = None
    for match in TIED.finditer(note.text):
        lead = (match["lead"] or "next week").casefold()
        weekday = (match["weekday"] or match["after"] or "").casefold()
        words = match["day"] or match["then"]
        years = (
            [""]
            if re.search(r"\d{4}", words)
            else [f" {note.date.year + offset}" for offset in (0, 1, -1)]
        )
        days = [
            date.fromisoformat(value)
            for year in years
            if (value := deadline(words + year, date.min))
        ]
        days = [d for d in days if not weekday or WEEKDAYS[d.weekday()] == weekday]
        if not days or (lead == "this" and not weekday):
            continue
        day = min(days, key=lambda d: abs(d - note.date))
        first, last = spoken(day, "this week" if lead == "this" else lead)
        if lead == "this":
            last = day
        if window and (first > window[1] or last < window[0]):
            return None  # The phrases contradict each other.
        if window:
            first, last = max(first, window[0]), min(last, window[1])
            match = window[2]
        window = first, last, match
    return window


def snippet(text: str, start: int, end: int) -> str:
    """Return a short quote around a match, cut at word boundaries."""
    first = max(text.rfind("\n", 0, start) + 1, start - 58)
    last = text.find("\n", end)
    last = min(last if last >= 0 else len(text), end + 56)
    quote = text[first:last].strip()
    if first and not text[first - 1].isspace():
        quote = "…" + quote.partition(" ")[2]
    if last < len(text) and not text[last].isspace():
        quote = quote.rpartition(" ")[0] + "…"
    return quote.strip()


def anchor(note: NoteInput) -> tuple[NoteInput, dict | None]:
    if note.reference == "confirmed":
        return note, None
    days = heading_dates(note)
    if len(days) == 1 and note.reference != "selected":
        return note.model_copy(
            update={"date": date.fromisoformat(days[0]), "time": None}
        ), None
    if note.reference is None:
        return note, None
    conflict = len(days) > 1 or (len(days) == 1 and days[0] != note.date.isoformat())
    meeting = bool(get_turns(note.text)) or re.search(
        r"\b(?:sync|meeting|transcript|standup|meeting minutes|catch[- ]?up|workshop)\b",
        note.text[:130],
        re.IGNORECASE,
    )
    # Mask absolute dates without changing the offsets of the text.
    undated = re.sub(
        rf"\b(?:{WEEKDAY},? )?{DATED}\b",
        lambda m: " " * len(m[0]),
        note.text,
        flags=re.IGNORECASE,
    )
    relative = RELATIVE.search(undated)
    window = None if days else meeting_window(note)
    if window and not window[0] <= note.date <= window[1]:
        first, last, match = window
        options = [first + timedelta(days=i) for i in range((last - first).days + 1)]
        span = (
            f"between {long_day(first)} and {long_day(last)}"
            if first != last
            else f"on {long_day(first)}"
        )
        return note, {
            "type": "clarify",
            "dates": [d.isoformat() for d in options[:3]],
            "excerpt": snippet(note.text, match.start(), match.end()),
            "reason": f"You chose {long_day(note.date)}, but the note says “{match[0]}”. That puts the meeting {span}.",
        }
    if conflict or (note.reference == "auto" and meeting and relative and not days):
        quote = snippet(note.text, relative.start(), relative.end()) if relative else ""
        reason = UNDATED
        if days:
            named = "more than one date" if len(days) > 1 else "a different day"
            reason = f"The top of the note names {named}."
        return note, {
            "type": "clarify",
            "dates": days[:3],
            "excerpt": quote,
            "reason": reason,
        }
    return note, None
