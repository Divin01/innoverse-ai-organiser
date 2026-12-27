"""Validate generated content and derive deadlines from quoted evidence."""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator

from .intent import VERBS
from .meeting import (
    HEADER,
    OPEN_REQUEST,
    SPEECH,
    actor_in,
    attribute,
    candidates,
    canonical,
    exact,
    get_turns,
    later_change,
)
from .timing import (
    DATED,
    ENDING,
    TIMING,
    VAGUE,
    action_title,
    deadline,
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
    """Commentary may run long. Shorten it instead of rejecting a whole analysis."""
    return BeforeValidator(lambda v: v[:limit] if isinstance(v, (str, list)) else v)


class Thought(Schema):
    """One question the model asks itself, answered from the note."""

    question: Annotated[str, clip(240)]
    answer: Annotated[str, clip(600)]


class Question(Schema):
    """Something only the human can settle."""

    field: Literal["owner", "deadline", "detail"]
    question: Annotated[str, clip(240)] = Field(min_length=1)
    why: Annotated[str, clip(400)] = Field(
        description="What in the note conflicts or is missing."
    )
    options: Annotated[list[Annotated[str, clip(80)]], clip(4)] = Field(
        description="Likely answers. Use YYYY-MM-DD for a deadline."
    )


class Action(Schema):
    why: Annotated[str, clip(400)] | None = Field(
        default=None,
        description="Work this out first: who finally agreed, what changed later and how the date follows from the calendar.",
    )
    title: str = Field(min_length=1, max_length=300)
    excerpt: str = Field(
        min_length=1,
        max_length=900,
        description="Verbatim contiguous passage containing the commitment, person and timing.",
    )
    support: Annotated[list[str], clip(3)] = Field(
        default=[],
        description="Other verbatim passages needed to prove the owner or the final deadline, e.g. the turn where that person accepted.",
    )
    owner: str | None = Field(
        max_length=80, description="Explicit assignee as written, otherwise null."
    )
    due: str | None = Field(
        max_length=100,
        description="Exact timing words including BOTH date and clock time as quoted, or vague timing, otherwise null.",
    )
    date: str | None = Field(
        default=None,
        description="The day those words mean as YYYY-MM-DD, or null when they name no single day.",
    )
    ask: Question | None = Field(
        default=None,
        description="Only when the whole note cannot settle a detail of this task.",
    )
    # Answers from the human. Never part of the schema the model fills in.
    settled: dict[Literal["owner", "deadline"], str] = {}


class MeetingDay(Schema):
    date: str
    quote: str


class Extraction(Schema):
    reflection: Annotated[list[Thought], clip(8)] = []
    meeting_day: MeetingDay | None = Field(
        default=None,
        description="Only when quoted words prove that the supplied meeting date is wrong.",
    )
    title: str = Field(min_length=1, max_length=120)
    summary: str = Field(min_length=1, max_length=900)
    tasks: list[Action] = Field(max_length=60)


class Revision(Schema):
    index: int
    replacement: Action | None = Field(
        description="Full corrected task, or null to remove an incorrect task."
    )


class Insight(Schema):
    kind: Literal["Decision", "Priority", "Risk", "Open question"]
    text: str = Field(min_length=1, max_length=200)
    excerpt: str = Field(min_length=1, max_length=400)


class Audit(Schema):
    """The second look: self-questioning first, then corrections."""

    reflection: Annotated[list[Thought], clip(8)] = []
    summary: Annotated[str, clip(900)] | None = Field(
        default=None, description="Corrected summary only if the current one is wrong."
    )
    project: str | None = Field(default=None, max_length=40)
    revisions: list[Revision] = Field(max_length=60)
    missed: list[Action] = Field(max_length=60)
    highlights: Annotated[list[str], clip(3)] = Field(
        description="Important decisions, risks or priorities. Each must be one SHORT exact contiguous quote.",
    )
    insights: Annotated[list[Insight], clip(6)] = []


class State(Schema):
    """Everything needed to continue after the human replies. The browser holds it."""

    draft: Extraction
    audit: Audit
    said: list[Annotated[str, clip(500)]] = Field(default=[], max_length=8)


class Answer(Schema):
    task: int = Field(ge=0, lt=60)
    field: Literal["owner", "deadline", "detail"]
    question: Annotated[str, clip(240)]
    answer: str = Field(max_length=500)


class Reply(Schema):
    note: NoteInput
    state: State
    answers: list[Answer] = Field(min_length=1, max_length=8)
    round: int = Field(default=1, ge=1, le=2)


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


def revise(draft: Extraction, audit: Audit) -> Extraction:
    changes = {edit.index: edit.replacement for edit in audit.revisions}
    if len(changes) != len(audit.revisions) or any(
        i < 0 or i >= len(draft.tasks) for i in changes
    ):
        raise InvalidDraft()
    tasks = []
    for i, task in enumerate(draft.tasks):
        changed = changes.get(i, task)
        # The human's answers outlive every later pass.
        if changed and changed is not task:
            changed = changed.model_copy(update={"settled": task.settled})
        if changed:
            tasks.append(changed)
    return Extraction(
        title=draft.title,
        summary=audit.summary or draft.summary,
        tasks=(tasks + audit.missed)[:60],
    )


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


def unclaimed(note: NoteInput, tasks: list[Action]) -> list[Action]:
    """Passages that read like commitments but have no task."""
    if get_turns(note.text):
        found = uncovered_promises(note.text, tasks)
    else:
        found = uncovered_requests(note.text, tasks)
    return found + open_requests(note.text, tasks + found)


def apply_audit(
    draft: Extraction,
    audit: Audit,
    note: NoteInput,
    *,
    recover: bool = True,
    said: tuple[str, ...] = (),
) -> dict:
    corrected = revise(draft, audit)
    tasks = corrected.tasks
    recovered = unclaimed(note, tasks) if recover else open_requests(note.text, tasks)
    tasks = sorted(
        tasks + recovered,
        key=lambda t: note.text.find(exact(note.text, t.excerpt) or t.excerpt),
    )[:60]
    result = verified(
        Extraction(title=draft.title, summary=corrected.summary, tasks=tasks),
        note,
        said,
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


def publish(
    result: dict, audit: Audit, said: tuple[str, ...] = (), final=False
) -> dict:
    """Separate what the reviewer sees from what a resumed analysis needs."""
    actions = [task.pop("source") for task in result["tasks"]]
    asked = 0
    for task in result["tasks"]:
        # Four questions is a conversation. More is a form, and review covers the rest.
        questions = [] if final else task.pop("ask", [])[: 4 - asked]
        task.pop("ask", None)
        asked += len(questions)
        if questions:
            task["ask"] = questions
    if asked:
        result["state"] = State(
            draft=Extraction(
                title=result["title"], summary=result["summary"], tasks=actions
            ),
            audit=Audit(
                project=audit.project,
                revisions=[],
                missed=[],
                highlights=audit.highlights,
                insights=audit.insights,
            ),
            said=list(said),
        ).model_dump(mode="json")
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


def calendar_day(value: str | None) -> str:
    try:
        return date.fromisoformat(value).isoformat() if value else ""
    except ValueError:
        return ""


@dataclass
class Findings:
    """Verified tasks, plus what the evidence does not support."""

    tasks: list[dict] = field(default_factory=list)
    problems: list[dict] = field(default_factory=list)


def examine(
    draft: Extraction,
    note: NoteInput,
    said: tuple[str, ...] = (),
    *,
    strict: bool = True,
) -> Findings:
    """Check a draft against the source without quietly discarding what it claims.

    A claim the evidence cannot support is a problem for the model to reconsider.
    If it survives that, it becomes a question for the human.
    """
    found = Findings()
    tasks = found.tasks
    seen = set()
    turns = get_turns(note.text)
    titles = [task.title for task in draft.tasks]
    for index, task in enumerate(draft.tasks):
        problems: list[tuple[str, bool]] = []
        source = exact(note.text, task.excerpt)
        if not source:
            if strict:
                raise InvalidDraft()
            found.problems.append(
                {"index": index, "problem": "The excerpt is not an exact quote."}
            )
            continue
        support = [q for raw in task.support if (q := exact(note.text, raw))]
        task = task.model_copy(update={"excerpt": source, "support": support})
        checks = []
        ask: dict[str, dict] = {}

        def question(name, text, why, options=(), asked=ask):
            choices = list(dict.fromkeys(option for option in options if option))
            asked[name] = {
                "field": name,
                "question": text,
                "why": why,
                "options": choices[:4],
            }

        excerpt, owner = contextual_evidence(task, note.text)
        if len(excerpt) > 900:
            raise InvalidDraft()
        owner, turn, unclear = attribute(note.text, excerpt, owner, turns)
        body = HEADER.sub("", excerpt).strip()

        # Owner. The acceptance is often in a different turn from the deadline.
        named = canonical(task.owner or "", turns)
        backed = False
        if named and (unclear or owner != named):
            backed = any(
                attribute(note.text, quote, task.owner, turns)[::2] == (named, False)
                for quote in support
            ) or any(
                re.search(rf"(?i)(?<!\w){re.escape(named.split()[0])}(?!\w)", words)
                for words in said
            )
            if backed:
                owner, unclear = named, False
        # A change the model already cites in support has been taken into account.
        moved = later_change(note.text, [excerpt], titles, index)
        changed = moved and later_change(note.text, [excerpt, *support], titles, index)
        direct = (
            owner
            and not unclear
            and (
                backed
                or (turn and turn.speaker == owner and SPEECH.search(body))
                or actor_in(body) == owner
            )
        )
        open_assignment = (
            OPEN_REQUEST.search(excerpt) and not SPEECH.search(body) and not backed
        )
        if open_assignment:
            owner, unclear = "", False
        if unclear:
            checks.append("Confirm who owns this task.")
            claim = f"{task.owner} as owner" if task.owner else "who owns this"
            problems.append(
                (
                    f"The quotes do not prove {claim}. Add the turn where that person accepted it to support, or correct the owner.",
                    not task.owner,
                )
            )
        vacant = re.search(
            r"(?i)\b(?:unassigned|no owner|whenever|no hard date|leave (?:it|that) open)\b",
            excerpt,
        )
        if (
            not owner
            and not open_assignment
            and not vacant
            and (
                unclear
                or (turn and not turn.speaker and SPEECH.search(excerpt))
                or re.search(r"(?i)\b(?:urgent|critical|asap|blocker)\b", excerpt)
            )
        ):
            question(
                "owner",
                "Who will handle this?",
                f"The note doesn’t clearly show that {task.owner} accepted this."
                if named
                else "The person who offered to do this isn’t identified."
                if turn and not turn.speaker
                else "The note doesn’t name one person for this.",
                [named],
            )

        # Deadline. The calendar and the model each work it out, then compare.
        timings = [m[0] for m in TIMING.finditer(body)]
        # Re-read the literal clause before asking. Never choose between two
        # dates by proximity, or silently replace a fabricated timing string.
        single = len(timings) == 1 and not re.search(
            r"(?i)\b(?:maybe|instead of|tentative|either|might|unsure|no rush|not confirmed|last|since|originally|yesterday)\b",
            body,
        )
        phrase = task.due or (timings[0] if single and turn and not moved else None)
        quotes = [excerpt, *support, *said]
        due, clock = "", None
        for quote in quotes if phrase else []:
            due, clock = resolve_due(phrase, quote, note.date, note.time)
            if due or clock:
                break
        quoted = phrase and any(
            phrase.casefold().strip(" .,") in quote.casefold() for quote in quotes
        )
        worked = calendar_day(task.date)
        vague = phrase and VAGUE.search(phrase) and not due
        flexible = re.search(
            r"(?i)\b(?:no rush|no (?:hard )?date|whenever|not confirmed)\b", excerpt
        )
        if phrase and not task.due:
            problems.append(
                (f'Your quote says "{phrase}" but due is null. Is that right?', True)
            )
        if moved and not phrase:
            checks.append("A later message changed this deadline.")
        elif changed:
            checks.append("The timing is unclear or changed. Confirm the deadline.")
            problems.append(
                (
                    f'A later passage changes this: "{changed}". Follow the final agreement and quote it in excerpt or support.',
                    False,
                )
            )
            question(
                "deadline",
                "When is this due?",
                f"Later in the note: “{changed[:220]}”",
                [due, worked],
            )
            due, clock = "", None
        elif phrase and due:
            # "Before Friday" is stored as Thursday, so either day is right.
            agreed = {due} | (
                {(date.fromisoformat(due) + timedelta(days=1)).isoformat()}
                if "before" in phrase.casefold()
                else set()
            )
            if worked and worked not in agreed:
                checks.append("Two readings of this deadline differ. Confirm the date.")
                problems.append(
                    (
                        f'"{phrase}" is {due} on the calendar, but you answered {worked}. Work it out again, then correct the date or the quoted words.',
                        False,
                    )
                )
                question(
                    "deadline",
                    "Which date is right?",
                    f"“{phrase}” can be read two ways.",
                    [due, worked],
                )
        elif phrase and (clash := weekday_clash(phrase, note.date)):
            checks.append("The weekday and the date don’t match. Confirm the deadline.")
            problems.append(
                (
                    f'"{phrase}" names a weekday that does not fall on that date. Look for other evidence in the note.',
                    False,
                )
            )
            question(
                "deadline",
                "Which day did they mean?",
                f"The weekday and date in “{phrase}” don’t match the calendar.",
                clash,
            )
        elif phrase and quoted and worked and not vague:
            due = worked
            checks.append(f"Mira worked out this date from “{phrase}”. Confirm it.")
            problems.append(
                (
                    f'The calendar cannot confirm that "{phrase}" means {worked}. Check it once more.',
                    True,
                )
            )
        elif phrase:
            if clock:
                checks.append("Choose a date for this time or clear the time.")
            elif vague and quoted:
                checks.append(f"“{phrase}” has no exact date.")
            else:
                checks.append("Check the deadline in the original note.")
                problems.append(
                    (
                        f'"{phrase}" is not in your quotes for this task. Quote the sentence that contains it, or correct due.',
                        False,
                    )
                )
            if (
                clock
                or re.search(r"(?i)\b(?:tomorrow|today|\w+day|\d{1,2}:\d\d)\b", phrase)
            ) and not flexible:
                question(
                    "deadline",
                    "When is this due?",
                    f"“{phrase}” doesn’t give a day I can confirm.",
                    [worked],
                )
        elif worked:
            checks.append("Check the deadline in the original note.")
            problems.append(
                (
                    f"You answered {worked} but gave no words from the note for it. Copy the exact timing words into due.",
                    False,
                )
            )
            question(
                "deadline",
                "When is this due?",
                "I couldn’t find the words that set this deadline.",
                [worked],
            )

        # The model's own question is more specific than a generic one. Drop it
        # when the evidence already settles that field.
        if task.ask:
            name = task.ask.field
            options = task.ask.options
            if name == "deadline":
                options = [calendar_day(o) or deadline(o, note.date) for o in options]
            already = ask.get(name)
            redundant = (name == "deadline" and due) or (
                name == "owner" and (owner or open_assignment or vacant)
            )
            if already or not redundant:
                question(
                    name,
                    task.ask.question,
                    task.ask.why or (already["why"] if already else ""),
                    [*options, *(already["options"] if already else [])],
                )
        # Once the human has answered, neither the model nor a rule overrules it.
        if "owner" in task.settled:
            owner = task.settled["owner"] or owner
            ask.pop("owner", None)
            if task.settled["owner"]:
                checks = [c for c in checks if "owns" not in c]
        if "deadline" in task.settled:
            answer = calendar_day(task.settled["deadline"])
            ask.pop("deadline", None)
            if answer:
                due = answer
                checks = [c for c in checks if "owns" in c]
        found.problems.extend(
            {"index": index, "problem": problem, **({"soft": True} if soft else {})}
            for problem, soft in problems
        )

        title = action_title(task.title, due, clock, note.date, note.time)
        if owner:
            title = re.sub(
                rf"(?i)^{re.escape(owner)}\s+(?:to|will|must)\s+(?=\w)", "", title
            )
            title = title[0].upper() + title[1:]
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
                "check": " ".join(checks)[:240],
                **({"why": task.why} if task.why else {}),
                **({"ask": list(ask.values())} if ask else {}),
                "source": task,
            }
        )
    return found


def verified(draft: Extraction, note: NoteInput, said: tuple[str, ...] = ()) -> dict:
    return {
        "title": draft.title,
        "summary": draft.summary,
        "tasks": examine(draft, note, said).tasks,
        "referenceDate": note.date.isoformat(),
        "referenceTime": note.time or "",
    }
