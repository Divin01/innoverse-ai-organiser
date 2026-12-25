"""Resolve the meeting date before inference, without retaining a server session."""

import re
from datetime import date

from .extraction import NoteInput
from .meeting import get_turns
from .timing import DATED, NAMED, WEEKDAY, deadline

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


def heading_dates(note: NoteInput) -> list[str]:
    """Look for metadata, never for milestones in the discussion or recording offsets."""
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
    # Mask absolute dates without moving offsets used for evidence display.
    undated = re.sub(
        rf"\b(?:{WEEKDAY},? )?{DATED}\b",
        lambda m: " " * len(m[0]),
        note.text,
        flags=re.IGNORECASE,
    )
    relative = RELATIVE.search(undated)
    if conflict or (note.reference == "auto" and meeting and relative and not days):
        quote = ""
        if relative:
            start = max(
                note.text.rfind("\n", 0, relative.start()) + 1, relative.start() - 58
            )
            end = note.text.find("\n", relative.end())
            end = min(end if end >= 0 else len(note.text), relative.end() + 56)
            quote = note.text[start:end].strip()
            if start and not note.text[start - 1].isspace():
                quote = "…" + quote.partition(" ")[2]
            if end < len(note.text) and not note.text[end].isspace():
                quote = quote.rpartition(" ")[0] + "…"
        return note, {"type": "clarify", "dates": days[:3], "excerpt": quote.strip()}
    return note, None
