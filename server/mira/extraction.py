"""Schemas for the answers of the model, and rule-based checks for drafts without a model.

agent.py and review.py use the schemas. The rules only apply if no model is available.
"""

import re
from datetime import date
from typing import Annotated, Literal, get_args

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from .intent import VERBS
from .meeting import (
    HEADER,
    OPEN_REQUEST,
    SPEECH,
    actor_in,
    attribute,
    candidates,
    get_turns,
    later_change,
)
from .timing import (
    DATED,
    ENDING,
    TIMING,
    action_title,
    resolve_due,
    weekday_clash,
)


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


def clip(limit: int):
    """Shorten long text and lists instead of rejecting the complete answer."""
    return BeforeValidator(lambda v: v[:limit] if isinstance(v, (str, list)) else v)


def shorten(limit: int):
    """Shorten displayed text at a word boundary."""

    def cut(value):
        if not isinstance(value, str) or len(value := value.strip()) <= limit:
            return value
        return value[: limit - 1].rsplit(None, 1)[0].rstrip(" ,;:–—-") + "…"

    return BeforeValidator(cut)


def blank(value) -> bool:
    """Whether a value is empty or a placeholder such as the word "null"."""
    return isinstance(value, str) and value.strip(" .\"'").casefold() in {
        "",
        "null",
        "none",
        "n/a",
    }


class Filled(Schema):
    """Base class for model answers. Placeholders in optional fields become None."""

    @model_validator(mode="before")
    @classmethod
    def leave_empty(cls, data):
        if not isinstance(data, dict):
            return data
        optional = {
            name
            for name, field in cls.model_fields.items()
            if type(None) in get_args(field.annotation)
        }
        return {k: None if k in optional and blank(v) else v for k, v in data.items()}


class Thought(Schema):
    """One question the model asks itself, answered from the note."""

    question: Annotated[str, shorten(240)]
    answer: Annotated[str, shorten(600)]


class Work(Schema):
    """One piece of work that the note mentions, followed to the last remark about it."""

    what: Annotated[str, shorten(160)] = Field(
        description="The work in a few words, starting with a verb."
    )
    last_word: Annotated[str, clip(240)] = Field(
        description="The last remark about it in the note, copied exactly and kept short."
    )
    ended: Literal["taken", "open", "done", "dropped", "idea", "decision"]


class Question(Schema):
    """Something only the human can settle."""

    field: Literal["owner", "deadline", "detail"]
    question: Annotated[str, shorten(240)] = Field(min_length=1)
    why: Annotated[str, shorten(400)] = Field(
        description="What in the note conflicts or is missing."
    )
    options: Annotated[list[Annotated[str, clip(80)]], clip(4)] = Field(
        description="Likely answers. Use YYYY-MM-DD for a deadline."
    )


class Named(Filled):
    """What each half of "Tuesday, 14 January" says, before anyone decides which is right."""

    weekday: Literal[
        "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"
    ]
    date: str = Field(description="The calendar date on its own as YYYY-MM-DD.")
    proof: str | None = Field(
        description="If that date is not that weekday: exact words from another part of the note about this same deadline that show which one is right. That other dates in the note are correct proves nothing. Else null."
    )


class Action(Filled):
    why: Annotated[str, shorten(400)] | None = Field(
        default=None,
        description="Understand this one first: who asked, who finally agreed, what changed later and how the deadline follows from the day they spoke.",
    )
    title: Annotated[str, shorten(300)] = Field(min_length=1)
    excerpt: Annotated[str, clip(900)] = Field(
        min_length=1,
        description="The one verbatim passage that best shows this task as finally agreed.",
    )
    owner: Annotated[str, clip(80)] | None = Field(
        description="Who finally took it on, by the fullest name in the note, or null.",
    )
    due: Annotated[str, clip(100)] | None = Field(
        description="The final timing words exactly as written, including clock time, or null. Words that only take a deadline away, such as no rush, are null.",
    )
    named: Named | None = Field(
        default=None,
        description="Only when due names both a weekday and a calendar date, in any form or language. Otherwise null.",
    )
    date: str | None = Field(
        default=None,
        description="The day you decided they mean as YYYY-MM-DD, or null when they name no single day.",
    )
    time: str | None = Field(
        default=None,
        description="The last minute that still counts as 24-hour HH:MM, so before 16:00 is 15:59. Null without a clock time.",
    )
    ask: Question | None = Field(
        default=None,
        description="Only when the whole note cannot settle a detail of this task.",
    )
    # The reviewer's answers. They are not part of the schema for the model.
    settled: dict[Literal["owner", "deadline"], str] = {}


class Anchor(Schema):
    """Words that tie a calendar date to the day on which they were spoken."""

    quote: Annotated[str, clip(160)] = Field(
        description="Their exact words, as short as possible."
    )
    date: str = Field(description="The calendar date they name, as YYYY-MM-DD.")
    lies: Literal[
        "today",
        "tomorrow",
        "yesterday",
        "this week",
        "next week",
        "last week",
        "not said",
    ] = Field(
        description="Where the words put that date, seen from the day they were spoken. today: they state that day, such as a heading or the date of a message. not said: they do not tell how far away it is, such as by Thursday, 9 March."
    )


class Clue(Schema):
    """One remark that tells something about the day on which the conversation took place."""

    quote: Annotated[str, clip(160)] = Field(
        description="Their exact words, as short as possible."
    )
    means: Annotated[str, clip(160)] = Field(
        description="What these words show, in a few words for the reader, such as: Wednesday was still to come."
    )
    today: Literal["is", "is not", "is before", "is after", "unknown"] = Field(
        description="The same as a statement about the day they spoke, completed by weekday. unknown: the words tell nothing about it."
    )
    weekday: Literal[
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
        "the weekend",
    ]


class Promise(Schema):
    """Open work with a deadline that is counted from the day of the conversation."""

    what: Annotated[str, shorten(80)] = Field(
        description="Whose work it is and what, in a few words, such as: Kabelo's pull request."
    )
    due: Annotated[str, clip(60)] = Field(
        description="The words that set the deadline, copied exactly, such as: tomorrow morning."
    )


class MeetingDay(Schema):
    """When the conversation took place, which every relative deadline counts from."""

    source: Literal["record", "own list"] = Field(
        description="record: something said or written before it was pasted, such as a transcript, a voice memo, a chat, an email, minutes or notes about a meeting. own list: nothing but to-dos that the writer just typed for themself."
    )
    anchors: Annotated[list[Anchor], clip(4)] = Field(
        description="The words with a calendar date that state the day or fix its week. Empty without such words."
    )
    clues: Annotated[list[Clue], clip(12)] = Field(
        description="One entry for each remark that tells something about the weekday. Empty when the note states the day."
    )
    promises: Annotated[list[Promise], clip(8)] = Field(
        description="The open work whose deadline is counted from that day and was not lifted later. Empty when there is none."
    )


class Extraction(Filled):
    work: Annotated[list[Work], clip(60)] = []
    reflection: Annotated[list[Thought], clip(8)] = []
    title: Annotated[str, shorten(120)] = Field(min_length=1)
    # Can be empty, because a reread can still add it. finish() always returns a summary.
    summary: Annotated[str, shorten(900)]
    tasks: list[Action] = Field(max_length=60)

    @field_validator("summary")
    @classmethod
    def real_summary(cls, value: str) -> str:
        return "" if blank(value) else value

    @property
    def open_work(self) -> list[str]:
        """The pieces of work that still have to be done, with or without an owner."""
        return [item.what for item in self.work if item.ended in {"taken", "open"}]


class Revision(Filled):
    index: int
    replacement: Action | None = Field(
        description="Full corrected task, or null to remove an incorrect task."
    )


class Insight(Schema):
    kind: Literal["Decision", "Priority", "Risk", "Open question"]
    text: Annotated[str, shorten(300)] = Field(min_length=1)
    excerpt: Annotated[str, clip(400)] = Field(min_length=1)


class Recheck(Filled):
    """Another look at a draft that is nearly settled: only what still has to change."""

    reflection: Annotated[list[Thought], clip(8)] = []
    summary: Annotated[str, shorten(900)] | None = Field(
        default=None, description="Corrected summary only if the current one is wrong."
    )
    revisions: list[Revision] = Field(max_length=60)
    missed: list[Action] = Field(max_length=60)


class Audit(Recheck):
    """The second look: self-questioning first, then corrections and key points."""

    project: Annotated[str, clip(40)] | None = None
    insights: Annotated[list[Insight], clip(6)] = []
    highlights: Annotated[list[str], clip(3)] = Field(
        default=[],
        description="Only when insights is empty. Each must be one SHORT exact contiguous quote.",
    )


class State(Schema):
    """State for continuing an analysis with the reviewer's answers. Kept by the browser."""

    draft: Extraction
    audit: Audit
    # The day the draft is based on. A different day in the reply is a correction.
    day: date | None = None
    said: list[Annotated[str, clip(500)]] = Field(default=[], max_length=16)
    mode: Literal["extractive"] | None = None


class Answer(Schema):
    task: int = Field(ge=0, lt=60)
    field: Literal["owner", "deadline", "detail"]
    question: Annotated[str, clip(240)]
    answer: str = Field(max_length=500)


class Reply(Schema):
    note: NoteInput
    state: State
    answers: list[Answer] = Field(default=[], max_length=8)
    round: int = Field(default=1, ge=1, le=2)


class InvalidDraft(Exception):
    """The model's answer is invalid or quotes text that is not in the note."""


def uncovered_requests(text: str, existing: list[Action]) -> list[Action]:
    """Find standalone requests that the existing tasks don't cover."""
    result = []
    # Cancelled and changed plans can't be resolved by rule, so nothing is added.
    if re.search(
        r"\b(cancel\w*|already|no longer|ignore|discard|instead|completed|done|don't|not needed)\b",
        text,
        re.IGNORECASE,
    ):
        return result
    # The excerpt keeps the complete line. The title leaves out bullets and introductory phrases.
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
    """Find open requests such as "someone needs to", unless they were settled later."""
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
        # Skip requests that were cancelled, handed over or completed later.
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
    """Find spoken commitments that the existing tasks don't cover."""
    turns = get_turns(text)
    found: list[Action] = []
    if not turns:
        return found
    # Nothing is added if the conversation contains a possible cancellation.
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


def revise(draft: Extraction, audit: Audit) -> Extraction:
    changes = {edit.index: edit.replacement for edit in audit.revisions}
    if len(changes) != len(audit.revisions) or any(
        i < 0 or i >= len(draft.tasks) for i in changes
    ):
        raise InvalidDraft()
    tasks = []
    for i, task in enumerate(draft.tasks):
        changed = changes.get(i, task)
        # The reviewer's answers are kept in every later pass.
        if changed is None and any(task.settled.values()):
            changed = task
        if changed and changed is not task:
            changed = changed.model_copy(update={"settled": task.settled})
        if changed:
            tasks.append(changed)
    return Extraction(
        title=draft.title,
        summary=audit.summary or draft.summary,
        tasks=(tasks + audit.missed)[:60],
        work=draft.work,
    )


def project_name(text: str, proposed: str | None) -> str:
    """Suggest a project name, which the user confirms in the review."""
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
) -> dict:
    corrected = revise(draft, audit)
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
    if audit.insights:
        result["insights"] = [
            item.model_dump() for item in audit.insights if item.excerpt in note.text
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
    """Complete a quote that leaves out an adjacent and unambiguous name or deadline."""
    quote, owner = task.excerpt, task.owner or ""
    if text.count(quote) != 1:
        return quote, owner
    position = text.index(quote)
    prefix = text[max(0, position - 110) : position]
    # A turn can contain several commitments. A quote of several sentences is reduced to one if
    # only that sentence matches the task.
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
    # Complete a deadline that was cut off within its phrase.
    if task.due and quote.casefold().endswith(task.due.casefold()):
        start = position + len(quote) - len(task.due)
        timing = TIMING.match(text, start)
        if timing and len(task.due) < len(timing[0]) and timing.end() - position <= 900:
            quote = text[position : timing.end()]
    # Add a deadline that directly follows the quote in the same clause.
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
    # Add a name that was separated from its verb, such as "Sarah | is sending".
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


def question(field: str, text: str, why: str, *options: str) -> dict:
    choices = [option for option in options if option]
    return {"field": field, "question": text, "why": why, "options": choices}


def verified(draft: Extraction, note: NoteInput) -> dict:
    tasks = []
    seen = set()
    turns = get_turns(note.text)
    titles = [task.title for task in draft.tasks]
    for index, task in enumerate(draft.tasks):
        if task.excerpt not in note.text:
            raise InvalidDraft()
        checks = []
        excerpt, owner = contextual_evidence(task, note.text)
        if len(excerpt) > 900:
            raise InvalidDraft()
        owner, turn, unclear = attribute(note.text, excerpt, owner, turns)
        body = HEADER.sub("", excerpt).strip()
        changed = turn and later_change(note.text, excerpt, titles, index)
        direct = (
            owner
            and not unclear
            and (
                (turn and turn.speaker == owner and SPEECH.search(body))
                or actor_in(body) == owner
            )
        )
        open_assignment = OPEN_REQUEST.search(excerpt) and not SPEECH.search(body)
        if open_assignment:
            owner, unclear = "", False
        if unclear:
            checks.append("Confirm who owns this task.")
        due = ""
        clock = None
        timings = [m[0] for m in TIMING.finditer(body)]
        # Without a deadline in the draft, the quote is used if it contains exactly one.
        single = len(timings) == 1 and not re.search(
            r"(?i)\b(?:maybe|instead of|tentative|either|might|unsure|no rush|not confirmed|last|since|originally|yesterday)\b",
            body,
        )
        phrase = task.due or (timings[0] if single and turn else None)
        if phrase:
            due, clock = resolve_due(phrase, excerpt, note.date, note.time)
        found = due
        if changed and phrase:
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
            ask.append(
                question(
                    "owner",
                    "Who will handle this?",
                    "The note doesn’t clearly name one person.",
                )
            )
        if changed and phrase:
            ask.append(
                question(
                    "deadline",
                    "When is this due?",
                    f"Later in the note: “{changed[:220]}”",
                    found,
                )
            )
        elif (
            not due
            and (
                clock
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
            ask.append(
                question(
                    "deadline",
                    "When is this due?",
                    "The note doesn’t give one clear day.",
                    *weekday_clash(phrase or "", note.date),
                )
            )
        # An accepted request replaces the earlier one with the same title and day.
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
