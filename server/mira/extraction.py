"""Validate generated content and derive deadlines from quoted evidence."""

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .intent import VERBS
from .meeting import (
    HEADER,
    OPEN_REQUEST,
    SPEECH,
    actor_in,
    attribute,
    candidates,
    get_turns,
    relaxed_deadline,
)
from .timing import DATED, ENDING, TIMING, action_title, resolve_due


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NoteInput(Schema):
    text: str = Field(min_length=1, max_length=50_000)
    date: date
    reference: Literal["auto", "selected", "confirmed"] | None = None
    time: str | None = Field(default=None, pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")

    @field_validator("date", mode="before")
    @classmethod
    def calendar_day(cls, value):
        if not isinstance(value, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value
        ):
            raise ValueError("Use YYYY-MM-DD")
        return value


class Action(Schema):
    uncertain: Literal["date", "owner", "both"] | None = None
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
        description="Exact timing words including BOTH date and clock time as quoted, or vague timing, otherwise null.",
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
    project: str | None = Field(default=None, max_length=40)
    revisions: list[Revision] = Field(max_length=60)
    missed: list[Action] = Field(max_length=60)
    highlights: list[str] = Field(
        max_length=3,
        description="Important decisions, risks or priorities. Each must be one SHORT exact contiguous quote.",
    )


class Insight(Schema):
    kind: Literal["Decision", "Priority", "Risk", "Open question"]
    text: str = Field(min_length=1, max_length=200)
    excerpt: str = Field(min_length=1, max_length=400)


class MeetingReview(Schema):
    revisions: list[Revision] = Field(max_length=60)
    missed: list[Action] = Field(max_length=60)
    insights: list[Insight] = Field(max_length=6)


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
        timing = ENDING.search(title)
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


def open_requests(text: str, existing: list[Action]) -> list[Action]:
    """An explicit open assignment can survive other changes of plan in the meeting."""
    found: list[Action] = []
    for match in OPEN_REQUEST.finditer(text):
        if len(existing) + len(found) >= 60:
            break
        clause = re.split(
            r"[.!?;\n—–]|\s+but\b", text[match.end() : match.end() + 300], maxsplit=1
        )[0].strip()
        before = re.split(
            r"[.!?\n]", text[max(0, match.start() - 100) : match.start()]
        )[-1]
        if (
            not re.match(rf"(?i)^(?:{VERBS})\s+\w", clause)
            or re.search(
                r"(?i)\b(if|maybe|said|whether|unless|might|think|no longer|not|assume)\b",
                before + " " + clause,
            )
            or len(clause.split()) > 22
        ):
            continue
        quote = text[match.start() : match.end() + len(clause)]
        timing = ENDING.search(clause)
        title = clause[: timing.start()] if timing else clause
        terms = (
            set(re.findall(r"[a-z0-9]{3,}", title.lower()))
            - set(VERBS.split("|"))
            - {
                "the",
                "with",
                "for",
                "and",
                "new",
                "our",
                "from",
                "this",
                "that",
                "has",
                "its",
            }
        )
        if not terms or any(
            quote in t.excerpt
            or t.excerpt in quote
            or len(
                terms.intersection(
                    re.findall(r"[a-z0-9]{3,}", (t.title + " " + t.excerpt).lower())
                )
            )
            >= min(2, len(terms))
            for t in existing + found
        ):
            continue
        later = text[match.end() + len(clause) :]
        # Never bring back an item after its own cancellation, handover or completion.
        if re.match(r"^\s*\?", later) or any(
            re.search(
                r"(?i)\b(?:cancel\w*|don['’]t|on hold|hold off|scrap\w*|ignore|already|no longer|completed|done|instead|not needed|will|i['’]ll)\b",
                line,
            )
            and not re.search(r"(?i)\b(?:keep|leave|left)\b[^.!?]*\bunassigned\b", line)
            and (
                terms.intersection(re.findall(r"[a-z0-9]{3,}", line.lower()))
                or (
                    i < 2
                    and re.search(
                        r"(?i)\b(?:it|(?:that|this)(?=\s+(?:is|has|was|can|instead|for now)\b|[ ,.!?]*$))\b",
                        line,
                    )
                )
            )
            for i, line in enumerate(re.split(r"[.!?\n]", later))
            if line.strip()
        ):
            continue
        found.append(
            Action(
                title=title[0].upper() + title[1:],
                excerpt=quote,
                owner=None,
                due=timing[1] if timing else None,
            )
        )
    return found


def uncovered_promises(text: str, existing: list[Action]) -> list[Action]:
    """Backstop for crisp spoken commitments, including a second verb in one turn."""
    turns = get_turns(text)
    found: list[Action] = []
    if not turns:
        return found
    # Never resurrect work when the conversation includes a potential cancellation.
    if re.search(
        r"(?i)\b(?:cancel\w*|disregard|instead|no longer|already (?:sent|done|booked|completed)|taken over|scrap\w*|won['’]t|don['’]t need)\b",
        text,
    ):
        return found
    for excerpt, line in candidates(text, turns):
        match = re.match(
            r"(?i)^(?:yes,?\s+)?(?:i(?:['’]ll| will| must| need to)|we agreed to)\s+(.+)$",
            line,
        )
        if not match or len(line) > 155 or text.count(excerpt) != 1:
            continue
        parts = re.split(rf"(?i)\s+and(?: then)?\s+(?=(?:{VERBS})\b)", match[1])
        subject = ""
        for part in parts:
            part = part.strip(". !,")
            if not re.match(rf"(?i)^(?:{VERBS})\s+\w", part):
                continue
            timing = ENDING.search(part)
            title = part[: timing.start()] if timing else part
            if subject and len(subject.split()) <= 5:
                title = re.sub(
                    r"(?i)\bit\b", lambda _, noun=subject: noun, title, count=1
                )
            verb, _, obj = title.partition(" ")
            subject = obj
            if len(obj) < 4 or re.search(
                r"(?i)\b(it|them|everything|anything|that|this|those|something|all|now|because|maybe|if)\b",
                obj,
            ):
                continue
            terms = set(re.findall(r"[^\W\d_]{4,}", obj.casefold())) - {
                "from",
                "with",
                "also",
                "into",
                "then",
                "group",
            }
            if not terms:
                continue
            related = [
                t
                for t in existing + found
                if any(term in t.title.casefold() for term in terms)
            ]
            if any(verb.casefold() in t.title.casefold() for t in related):
                continue
            if related and len(parts) == 1:
                continue
            if any(
                part.casefold() in t.excerpt.casefold()
                and (len(parts) == 1 or verb.casefold() in t.title.casefold())
                for t in existing + found
            ):
                continue
            if len(existing) + len(found) == 60:
                return found
            found.append(
                Action(
                    title=title[0].upper() + title[1:],
                    owner=None,
                    due=timing[1] if timing else None,
                    excerpt=excerpt,
                )
            )
    return found


def revise(draft: Extraction, audit: Audit | MeetingReview) -> Extraction:
    changes = {edit.index: edit.replacement for edit in audit.revisions}
    if len(changes) != len(audit.revisions) or any(
        i < 0 or i >= len(draft.tasks) for i in changes
    ):
        raise InvalidDraft()
    revised = [changes.get(i, task) for i, task in enumerate(draft.tasks)]
    tasks = [t for t in revised if t] + audit.missed
    return Extraction(title=draft.title, summary=draft.summary, tasks=tasks)


def project_name(text: str, proposed: str | None) -> str:
    """Suggest only. The user must confirm project creation or linking."""
    group = re.match(
        r"(?i)^WhatsApp Group:\s*(Project [\w &'-]{1,32}?)(?:\s+[–—-]\s+|\n|$)", text
    )
    if group:
        return group[1].strip()
    explicit = re.findall(
        r"(?im)^project\s*[:=-]\s*([^\n,;.!?]{1,40})(?=$|[,;.!?])", text
    )
    if explicit:
        names = {name.strip() for name in explicit}
        return proposed if len(names) == 1 and proposed in names else ""
    heading = re.fullmatch(
        rf"(?i)(?:(?:quick|team|weekly|project) )?(?:sync|standup|catch[- ]?up|review|meeting) *[—–:|-] *([^()!?,;]{{2,40}}?) +\({DATED}\)",
        text.partition("\n")[0].strip(),
    )
    if heading and re.search(
        r"(?i)\b(?:rollout|migration|release|launch|project|redesign|implementation|upgrade|phase|integration|pilot)\b",
        heading[1],
    ):
        return heading[1].strip()
    return proposed if proposed and proposed in text else ""


def apply_audit(
    draft: Extraction,
    audit: Audit,
    note: NoteInput,
    *,
    recover: bool = True,
    meeting: MeetingReview | None = None,
) -> dict:
    corrected = revise(draft, audit)
    if meeting:
        corrected = revise(corrected, meeting)
    tasks = corrected.tasks
    recovered = []
    if recover:
        if get_turns(note.text):
            recovered = uncovered_promises(note.text, tasks)
        else:
            recovered = uncovered_requests(note.text, tasks)
    recovered.extend(open_requests(note.text, tasks + recovered))
    tasks.extend(recovered)
    tasks.sort(key=lambda t: note.text.find(t.excerpt))
    result = verified(
        Extraction(title=draft.title, summary=draft.summary, tasks=tasks), note
    )
    for task in result["tasks"]:
        if any(
            t.excerpt == task["excerpt"] and t.title == task["title"] for t in recovered
        ):
            task["check"] = (
                "Check this additional request against the source. " + task["check"]
            )
    if meeting:
        result["insights"] = [
            item.model_dump() for item in meeting.insights if item.excerpt in note.text
        ]
    result["people"] = list(
        dict.fromkeys(t.speaker for t in get_turns(note.text) if t.speaker)
    )[:24]
    result["project"] = project_name(note.text, audit.project)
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


def contextual_evidence(task: Action, text: str) -> tuple[str, str]:
    """Recover a clipped antecedent only when it is adjacent and unambiguous."""
    quote, owner = task.excerpt, task.owner or ""
    if text.count(quote) != 1:
        return quote, owner
    position = text.index(quote)
    prefix = text[max(0, position - 110) : position]
    # A turn can contain two commitments with different clocks. Narrow a
    # multi-sentence citation only when one sentence uniquely matches the task.
    parts = re.split(r"(?<=[.!?])\s+", quote)
    if len(parts) > 1:
        terms = set(re.findall(r"\w{4,}", task.title.casefold())) - {
            "with",
            "from",
            "that",
            "this",
        }
        matches = [
            p for p in parts if terms.intersection(re.findall(r"\w{4,}", p.casefold()))
        ]
        if len(matches) == 1 and (
            not task.due or task.due.casefold() in matches[0].casefold()
        ):
            quote = matches[0]
            position = text.index(quote, position)
            prefix = text[max(0, position - 110) : position]
    # Extend only a quoted timing suffix, and only within this same phrase.
    if task.due and quote.casefold().endswith(task.due.casefold()):
        start = position + len(quote) - len(task.due)
        timing = TIMING.match(text, start)
        if timing and len(task.due) < len(timing[0]) and timing.end() - position <= 900:
            quote = text[position : timing.end()]
    # Sometimes the excerpt stops immediately before the due phrase. Recover
    # only a contiguous suffix of this clause, never the next speaker's words.
    end = position + len(quote)
    joiner = re.match(r",?[ \t]+", text[end:])
    if (
        joiner
        and not TIMING.search(HEADER.sub("", quote))
        and not quote.endswith((".", "?", "!"))
    ):
        suffix = TIMING.match(text, end + joiner.end())
        if (
            suffix
            and suffix.end() - position <= 900
            and (not task.due or task.due.casefold() in suffix[0].casefold())
        ):
            quote = text[position : suffix.end()]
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
    turns = get_turns(note.text)
    for task in draft.tasks:
        if task.excerpt not in note.text:
            raise InvalidDraft()
        checks = []
        excerpt, owner = contextual_evidence(task, note.text)
        if len(excerpt) > 900:
            raise InvalidDraft()
        owner, turn, unclear = attribute(note.text, excerpt, owner, turns)
        body = HEADER.sub("", excerpt).strip()
        changed = turn and relaxed_deadline(
            note.text, turn, task.title + " " + body, excerpt
        )
        direct = (
            owner
            and not unclear
            and (
                (turn and turn.speaker == owner and SPEECH.search(body))
                or actor_in(body) == owner
            )
        )
        if task.uncertain in {"owner", "both"} and not (direct and not changed):
            owner, unclear = "", True
        open_assignment = OPEN_REQUEST.search(excerpt) and not SPEECH.search(body)
        if open_assignment:
            owner, unclear = "", False
        if unclear:
            checks.append("Confirm who owns this task.")
        due = ""
        clock = None
        timings = [m[0] for m in TIMING.finditer(body)]
        # Re-read the literal clause before asking. Never choose between two
        # dates by proximity, or silently replace a fabricated timing string.
        single = len(timings) == 1 and not re.search(
            r"(?i)\b(?:maybe|instead of|tentative|either|might|unsure|no rush|not confirmed|last|since|originally|yesterday)\b",
            body,
        )
        phrase = task.due or (timings[0] if single and turn else None)
        if phrase:
            due, clock = resolve_due(phrase, excerpt, note.date, note.time)
        if (changed and phrase) or (
            task.uncertain in {"date", "both"} and not (single and due and turn)
        ):
            due, clock = "", None
            checks.append("The timing is unclear or changed. Confirm the deadline.")
        elif phrase:
            if clock and not due:
                checks.append("Choose a date for this time or clear the time.")
            elif not due:
                checks.append("Check the deadline in the original note.")
        title = action_title(task.title, due, clock, note.date, note.time)
        if owner:
            title = re.sub(
                rf"(?i)^{re.escape(owner)}\s+(?:to|will|must)\s+(?=\w)", "", title
            )
            title = title[0].upper() + title[1:]
        ask = []
        if (
            not owner
            and not open_assignment
            and (
                unclear
                or (turn and not turn.speaker and SPEECH.search(excerpt))
                or re.search(r"(?i)\b(?:urgent|critical|asap|blocker)\b", excerpt)
            )
            and not re.search(
                r"(?i)\b(?:unassigned|no owner|whenever|no hard date|leave (?:it|that) open)\b",
                excerpt,
            )
        ):
            ask.append("owner")
        if (
            not due
            and not changed
            and (
                clock
                or task.uncertain in {"date", "both"}
                or (
                    task.due
                    and re.search(
                        r"(?i)\b(?:tomorrow|today|\w+day|\d{1,2}:\d\d)\b", task.due
                    )
                )
            )
            and not re.search(
                r"(?i)\b(?:no rush|no (?:hard )?date|whenever|not confirmed)\b", excerpt
            )
        ):
            ask.append("deadline")
        # An accepted handoff can include a more precise time than the earlier
        # request. Match the same outcome and day, never two independent promises.
        if direct and turn and owner == turn.speaker:
            for previous in tasks.copy():
                if (
                    previous["title"].casefold() != title.casefold()
                    or previous["date"] != due
                    or previous.get("time") not in (None, clock)
                    or not re.search(
                        r"(?i)\b(?:can|could|would) you\b", previous["excerpt"]
                    )
                ):
                    continue
                start = note.text.find(previous["excerpt"])
                if start < 0 or start >= turn.start:
                    continue
                between = note.text[start + len(previous["excerpt"]) : turn.start]
                if previous["owner"] == owner or re.search(
                    r"(?i)\b(?:on leave|cover|instead|can't|cannot|unavailable|take over)\b",
                    between,
                ):
                    tasks.remove(previous)
                    seen.discard(
                        (
                            title.casefold(),
                            previous["owner"].casefold(),
                            due,
                            previous.get("time"),
                        )
                    )
        key = (title.casefold(), owner.casefold(), due, clock)
        if key in seen:
            continue
        seen.add(key)
        tasks.append(
            {
                "title": title,
                "speaker": turn.speaker if turn else "",
                "timestamp": turn.time if turn else "",
                "excerpt": excerpt,
                "owner": owner,
                "date": due,
                **({"time": clock} if clock else {}),
                "check": " ".join(checks),
                **({"ask": ask} if ask else {}),
            }
        )
    return {
        "title": draft.title,
        "summary": draft.summary,
        "tasks": tasks,
        "referenceDate": note.date.isoformat(),
        "referenceTime": note.time or "",
    }
