"""Validate generated content and derive calendar days from quoted evidence."""

import re
from datetime import date, datetime, timedelta

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NoteInput(Schema):
    text: str = Field(min_length=1, max_length=50_000)
    date: date

    @field_validator("date", mode="before")
    @classmethod
    def calendar_day(cls, value):
        if not isinstance(value, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value
        ):
            raise ValueError("Use YYYY-MM-DD")
        return value


class Action(Schema):
    title: str = Field(min_length=1, max_length=300)
    excerpt: str = Field(
        min_length=1,
        max_length=900,
        description="Verbatim contiguous passage containing the commitment, person and timing.",
    )
    owner: str | None = Field(
        max_length=80, description="Explicit assignee as written, otherwise null."
    )
    due: str | None = Field(
        max_length=100,
        description="Exact timing words from the excerpt, including vague deadlines, otherwise null.",
    )


class Extraction(Schema):
    title: str = Field(min_length=1, max_length=120)
    summary: str = Field(min_length=1, max_length=900)
    tasks: list[Action] = Field(max_length=60)


class Revision(Schema):
    index: int
    replacement: Action | None = Field(
        description="Full corrected task, or null to remove an incorrect task."
    )


class Audit(Schema):
    revisions: list[Revision] = Field(max_length=60)
    missed: list[Action] = Field(max_length=60)
    highlights: list[str] = Field(
        max_length=3,
        description="Important decisions, risks or priorities. Each must be one SHORT exact contiguous quote.",
    )


class InvalidDraft(Exception):
    """Model response is incomplete or includes an unsupported passage."""


def uncovered_requests(text: str, existing: list[Action]) -> list[Action]:
    """Surface standalone unchecked commands that neither model pass covered."""
    result = []
    # Explicit cancellations and superseded plans need contextual judgement.
    if re.search(
        r"\b(cancel\w*|already|no longer|ignore|discard|instead|completed|done|don't|not needed)\b",
        text,
        re.IGNORECASE,
    ):
        return result
    # Keep the exact quote for the UI. The command itself may follow a
    # bullet, a spoken transition or a first-person commitment.
    for line in re.split(r"\n+|(?<=[.!?])\s+", text):
        line = line.strip()
        value = re.sub(
            r"^(?:(?:[-*•]|\d+[.)]|todo:|action:)\s*(?:\[ \]\s*)?|(?:also|please|oh also),?\s+|i (?:need to|will|must|have to)\s+|remind me to\s+)",
            "",
            line,
            flags=re.IGNORECASE,
        )
        if (
            value == line
            or len(line) > 280
            or not re.match(
                r"^(?:send|confirm|review|book|call|prepare|schedule|draft|fix|share|submit|check|update|email|organise)\s+\S",
                value,
                re.IGNORECASE,
            )
        ):
            continue
        if any(
            t.excerpt in line or value.rstrip(".!") in t.excerpt
            for t in existing + result
        ):
            continue
        if re.search(
            r"[?;]|\b(if|maybe|might|could|possibly|optional)\b", value, re.IGNORECASE
        ):
            continue
        title = value.strip().rstrip(".!")
        timing = re.search(
            r"\s+(?:(?:on|by|due)\s+)?(today|tomorrow|tonight|next week|\d{4}-\d{2}-\d{2}|(?:mon|tues|wednes|thurs|fri|satur|sun)day)$",
            title,
            re.IGNORECASE,
        )
        result.append(
            Action(
                title=(title[0].upper() + title[1:])[
                    : timing.start() if timing else None
                ],
                owner=None,
                due=timing[1] if timing else None,
                excerpt=line,
            )
        )
    return result


def apply_audit(draft: Extraction, audit: Audit, note: NoteInput) -> dict:
    changes = {edit.index: edit.replacement for edit in audit.revisions}
    if len(changes) != len(audit.revisions) or any(
        i < 0 or i >= len(draft.tasks) for i in changes
    ):
        raise InvalidDraft()
    revised = [changes.get(i, task) for i, task in enumerate(draft.tasks)]
    tasks = [t for t in revised if t] + audit.missed
    recovered = uncovered_requests(note.text, tasks)
    tasks.extend(recovered)
    tasks.sort(key=lambda t: note.text.find(t.excerpt))
    result = verified(
        Extraction(title=draft.title, summary=draft.summary, tasks=tasks), note
    )
    for task in result["tasks"]:
        if any(t.excerpt == task["excerpt"] for t in recovered):
            task["check"] = (
                "Check this additional request against the source. " + task["check"]
            )
    marked = re.findall(
        r"(?im)^.*?\b(?:important|priority|blocked|decision):\s*([^\n.!?]{3,200}[.!?]?)",
        note.text,
    )
    result["highlights"] = list(
        dict.fromkeys(
            quote
            for quote in marked + audit.highlights
            if 0 < len(quote) <= 220 and quote in note.text
        )
    )
    result["highlights"] = [
        q
        for i, q in enumerate(result["highlights"])
        if not any(q in earlier or earlier in q for earlier in result["highlights"][:i])
    ][:3]
    return result


def deadline(phrase: str, anchor: date) -> str:
    """Resolve unambiguous English dates only. Never guess missing years or date order."""
    value = re.sub(
        r"^(?:due\s+)?(?:by|on|before the end of|end of)\s+",
        "",
        phrase.lower().strip(" .,"),
    )
    offset = {"today": 0, "tonight": 0, "tomorrow": 1, "the day after tomorrow": 2}.get(
        value
    )
    # A bare weekday means its next occurrence, including the note day itself.
    weekdays = [
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
    ]
    weekday = value.removeprefix("this ")
    if weekday in weekdays:
        offset = (weekdays.index(weekday) - anchor.weekday()) % 7
    days = re.fullmatch(
        r"in (\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten) (day|week)s?",
        value,
    )
    if days:
        numbers = [
            "zero",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
        ]
        count = int(days[1]) if days[1].isdigit() else numbers.index(days[1])
        offset = count * (7 if days[2] == "week" else 1)
    try:
        if offset is not None:
            return (anchor + timedelta(days=offset)).isoformat()
        value = re.sub(r"(\d)(?:st|nd|rd|th)\b", r"\1", value.replace(",", ""))
        for pattern in ("%Y-%m-%d", "%d %B %Y", "%B %d %Y", "%d %b %Y", "%b %d %Y"):
            try:
                return datetime.strptime(value, pattern).date().isoformat()
            except ValueError:
                continue
    except OverflowError:
        pass
    return ""


def contextual_evidence(task: Action, text: str) -> tuple[str, str]:
    """Recover a clipped antecedent only when it is adjacent and unambiguous."""
    quote, owner = task.excerpt, task.owner or ""
    if text.count(quote) != 1:
        return quote, owner
    position = text.index(quote)
    prefix = text[max(0, position - 110) : position]
    # Include names split away from their verb by the model, e.g. 'Sarah | is sending'.
    if owner and re.match(r"(?i)^(will|needs?|must|has|is|should|to)\b", quote):
        subject = re.search(rf"(?<!\w){re.escape(owner)}\s+$", prefix, re.IGNORECASE)
        if subject:
            return subject[0] + quote, owner
    if not re.match(
        r"(?i)^(he|she|they)\s+(will|needs?|has|have|is|are|must|should)\b", quote
    ):
        return quote, owner
    antecedent = re.search(
        r"(?i:\b(?:with|spoke to|talked to|met|called|asked|phoned|checked in with))\s+"
        r"(?P<actor>[A-ZÀ-ÖØ-Þ][\w'-]+(?:\s+[A-ZÀ-ÖØ-Þ][\w'-]+)?)"
        r"[,.\s:\u2013\u2014\-]+$",
        prefix,
    )
    if not antecedent or (owner and owner.casefold() != antecedent["actor"].casefold()):
        return quote, owner
    extended = antecedent[0] + quote
    return (extended, antecedent["actor"]) if len(extended) <= 900 else (quote, owner)


def verified(draft: Extraction, note: NoteInput) -> dict:
    tasks = []
    seen = set()
    for task in draft.tasks:
        if task.excerpt not in note.text:
            raise InvalidDraft()
        checks = []
        excerpt, owner = contextual_evidence(task, note.text)
        if len(excerpt) > 900:
            raise InvalidDraft()
        if owner:
            name = re.escape(owner)
            # Full names or handles, never a substring of another name or a recipient.
            match = re.search(rf"(?<!\w){name}(?!\w)", excerpt, re.IGNORECASE)
            if (
                not match
                or owner.lower()
                in {
                    "i",
                    "me",
                    "we",
                    "us",
                    "you",
                    "he",
                    "she",
                    "they",
                    "unassigned",
                    "unknown",
                }
                or (
                    re.search(
                        r"\b(to|for|with|cc)\s+$",
                        excerpt[: match.start()],
                        re.IGNORECASE,
                    )
                    and not re.match(
                        r"[,.\s\u2013\u2014\-]+(?:he|she|they)\s+(?:will|needs?|has|have|is|are|must|should)\b",
                        excerpt[match.end() :],
                        re.IGNORECASE,
                    )
                )
            ):
                owner = ""
                checks.append("Confirm who owns this task.")
        elif re.match(r"(?i)^(he|she|they)\b", excerpt):
            checks.append("Confirm who owns this task.")
        due = ""
        if task.due:
            if task.due.casefold() in task.excerpt.casefold():
                due = deadline(task.due, note.date)
            if not due:
                checks.append("Check the deadline in the original note.")
        key = (task.title.casefold(), owner.casefold(), due)
        if key in seen:
            continue
        seen.add(key)
        tasks.append(
            {
                "title": task.title,
                "excerpt": excerpt,
                "owner": owner,
                "date": due,
                "check": " ".join(checks),
            }
        )
    return {"title": draft.title, "summary": draft.summary, "tasks": tasks}
