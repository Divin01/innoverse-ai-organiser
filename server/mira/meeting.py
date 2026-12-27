"""Locate exact source turns before attributing an action to a participant."""

import re
from dataclasses import dataclass

from .intent import FIRST, GROUP, VERBS, commitment

NAME = r"[A-ZÀ-ÖØ-Þ][\w'’.-]*(?:[ \t]+(?:(?:de|van|der|da|le|du|von|del|la)[ \t]+){0,2}[A-ZÀ-ÖØ-Þ][\w'’.-]*){0,3}"
HEADER = re.compile(
    rf"(?m)^[ \t]*(?:\[?(?P<time>\d{{1,3}}:\d\d(?::\d\d)?)\]?[ \t]+(?:[-–—][ \t]+)?"
    rf"(?P<speaker>Unknown [Nn]umber|(?:(?:Unidentified|Unknown) )?[Ss]peaker(?:[ #_-]*\d+)?|{NAME})"
    rf"(?:[ \t]*:[ \t]*|[ \t]*\r?$)"
    rf"|(?P<label>(?:[Ss]peaker[ #_-]*\d+|{NAME})):[ \t]*)"
)
GENERIC = {
    "someone",
    "i",
    "we",
    "me",
    "myself",
    "us",
    "you",
    "he",
    "she",
    "they",
    "it",
    "unassigned",
    "unknown",
    "everyone",
    "everybody",
    "team",
    "the team",
    "all",
    "group",
    "unidentified speaker",
    "speaker",
    "unknown speaker",
    "unknown number",
    "none",
    "tbd",
    "nobody",
}
NON_NAMES = GENERIC | {
    "action",
    "actions",
    "todo",
    "task",
    "tasks",
    "project",
    "summary",
    "important",
    "note",
    "notes",
    "meeting",
    "decision",
    "urgent",
    "priority",
    "deadline",
    "due",
    "blocked",
    "client",
    "please",
    "today",
    "tomorrow",
    "design",
    "reminder",
    "follow up",
    "owner",
    "update",
    "date",
    "next steps",
    "participants",
    "speakers",
    "project name",
    "context",
    "whatsapp group",
    "team meeting",
    "send",
    "email",
    "call",
    "share",
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
    "tonight",
    "somebody",
}
SPEECH = re.compile(
    rf"(?:{FIRST}|(?:^|[.!?]\s+)(?:and )?(?:yes[, ]+)?(?:i['’]m )?still on track (?:for|to)\b|\b(?:put|count|sign) me (?:down|in|up) (?:to|for)\b)",
    re.IGNORECASE,
)
OPEN_REQUEST = re.compile(
    r"\b(?:(?:someone|somebody|one of us) (?:needs? to|has to|must|should)|(?:we )?need (?:someone|somebody) to)\s+",
    re.IGNORECASE,
)
COLLECTIVE = re.compile(GROUP, re.IGNORECASE)
# Name patterns preserve case. Only the surrounding language is case-insensitive.
ASSIGNMENTS = [
    re.compile(
        rf"(?i:\b(?:asked|assigned to|delegated to|owner:|assigned:)\s+)(?P<actor>{NAME})(?=\s+to\b|[.,;:\n]|$)"
    ),
    re.compile(
        rf"(?<!\w)(?P<actor>{NAME})[,:]\s*(?i:(?:can you |could you |would you |please )+(?=\w+))"
    ),
    re.compile(
        rf"(?<!\w)(?P<actor>{NAME})\s+(?i:will|shall|promised to|agreed to|is going to|is responsible for|needs? to|has to|must|should|is \w+ing|to (?=(?:{VERBS})\b))\b"
    ),
    re.compile(
        rf"(?i:\b(?:with|spoke to|called|met|talked to)\s+)(?P<actor>{NAME})[,.\s:–—-]+(?i:(?:he|she|they)\s+(?:will|needs?|must|is|should))\b"
    ),
]


@dataclass(frozen=True)
class Turn:
    start: int
    body: int
    end: int
    speaker: str
    time: str


def unnamed(name: str) -> bool:
    return name.casefold() in GENERIC or bool(
        re.fullmatch(r"(?i)(?:(?:unknown|unidentified) )?speaker[ #_-]*\d*", name)
    )


def get_turns(text: str) -> list[Turn]:
    headers = []
    for match in HEADER.finditer(text):
        who = (match["speaker"] or match["label"]).strip()
        if not match["time"] and who.casefold() in NON_NAMES and not unnamed(who):
            continue
        if len(who) <= 80:
            headers.append(
                (
                    match.start(),
                    match.end(),
                    "" if unnamed(who) else who,
                    match["time"] or "",
                )
            )
    return [
        Turn(
            start,
            body,
            headers[i + 1][0] if i + 1 < len(headers) else len(text),
            who,
            time,
        )
        for i, (start, body, who, time) in enumerate(headers)
    ]


def locate(text: str, quote: str, turns: list[Turn]) -> Turn | None:
    start = text.find(quote)
    if start < 0 or text.find(quote, start + 1) != -1:
        return None
    return next(
        (t for t in turns if t.start <= start and start + len(quote) <= t.end), None
    )


def canonical(name: str, turns: list[Turn]) -> str:
    if not name or unnamed(name):
        return ""
    matches = {
        t.speaker
        for t in turns
        if t.speaker.casefold().split(" ")[0] == name.casefold()
    }
    if len(matches) > 1:
        return ""
    return next(iter(matches), name)


def actor_in(phrase: str) -> str:
    for pattern in ASSIGNMENTS:
        hits = []
        for match in pattern.finditer(phrase):
            actor = match["actor"].strip(".")
            if actor.casefold() in NON_NAMES or re.search(
                r"(?i)\b(?:or|to|for|cc|by|before|until|on|after)\s+$",
                phrase[: match.start()],
            ):
                continue
            hits.append(actor)
        if hits:
            return hits[0] if len(set(hits)) == 1 else ""
    return ""


def attribute(
    text: str, quote: str, owner: str, turns: list[Turn]
) -> tuple[str, Turn | None, bool]:
    """Use full names from a unique speaker heading. Never inherit the previous speaker."""
    turn = locate(text, quote, turns)
    phrase = quote
    if turn:
        phrase = text[
            max(turn.body, text.index(quote)) : text.index(quote) + len(quote)
        ].strip()
    explicit = actor_in(phrase)
    first = SPEECH.search(phrase)
    # A request for an unspecified volunteer isn't the speaker volunteering.
    if OPEN_REQUEST.search(phrase) and not first and not explicit:
        return "", turn, False
    if not first and turn and not explicit:
        # A clipped continuation such as "and email the team" may share
        # the actor of the same sentence, never an earlier speaker turn.
        prefix = text[turn.body : text.index(quote)]
        same_sentence = re.split(r"[.!?\n]", prefix)[-1]
        first_lead = SPEECH.search(same_sentence)
        if (
            first_lead
            and not same_sentence[first_lead.end() :].strip()
            and not actor_in(same_sentence)
        ):
            return turn.speaker, turn, not turn.speaker
        if (
            re.search(r"(?i)\b(and|then|also)\s*$", same_sentence)
            and SPEECH.search(same_sentence)
            and not actor_in(same_sentence)
        ):
            return turn.speaker, turn, not turn.speaker
    if turn and first and not explicit:
        if not turn.speaker or re.search(
            r"(?i)\b(?:he|she|they) said\b", phrase[: first.start()]
        ):
            return "", turn, True
        # The exact speaker heading is additional evidence, even if the quoted
        # sentence starts far into this turn. Don't borrow a name from a recipient.
        return (
            turn.speaker,
            turn,
            bool(owner and canonical(owner, turns) != turn.speaker),
        )
    if explicit and first and turn:
        if owner and canonical(owner, turns) == turn.speaker:
            return turn.speaker, turn, False
        if not owner:
            return "", turn, True
    if explicit and (not owner or explicit.casefold() == owner.casefold() or not first):
        resolved = canonical(explicit, turns)
        return (
            resolved,
            turn,
            not resolved or bool(owner and resolved != canonical(owner, turns)),
        )
    if first and not turn and not explicit:
        return "", turn, bool(owner or turns)
    if not owner or unnamed(owner) or owner.casefold() in NON_NAMES:
        return "", turn, bool(owner or re.match(r"(?i)^(he|she|they)\b", phrase))
    # Match a unique first name back to an actual participant, never a substring.
    alias = owner.split()[0] if any(t.speaker == owner for t in turns) else owner
    match = re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", phrase, re.IGNORECASE)
    if (
        not match
        or COLLECTIVE.search(phrase)
        or re.search(
            r"(?i)\b(?:to|for|with|cc|send|email|call|ask|contact|tell|by|before|until|on|after)\s+$",
            phrase[: match.start()],
        )
    ):
        return "", turn, True
    if (
        re.search(r"(?i)\b(?:and|or)\b.*?\b(?:he|she|they|will|must)\b", phrase)
        and not explicit
    ):
        return "", turn, True
    resolved = canonical(alias, turns)
    return resolved, turn, not resolved


def candidates(text: str, turns: list[Turn]):
    """Yield extractive candidates, retaining offsets and excluding filler and side talk."""
    pieces = [text[t.body : t.end] for t in turns] if turns else [text]
    if turns and turns[0].start:
        pieces.insert(0, text[: turns[0].start])
    for block in pieces:
        for sentence in re.split(
            r"\n+|(?<=[.!?])\s+|;\s+|\s+(?:and then|and)\s+(?=I['’ ]|[A-Z]\w+ (?:will|is |must|needs))",
            block,
        ):
            source = sentence.strip()
            if not source or len(source) > 300:
                continue
            line = re.sub(
                r"(?i)^(?:(?:well|so|okay|yeah|also|oh|um|alright|and then|and|sure|got it|just)[ ,]+)+",
                "",
                source,
            ).strip()
            if not line or (
                commitment(line) < 0.6
                and not OPEN_REQUEST.search(line)
                and not SPEECH.search(line)
            ):
                continue
            if re.search(
                r"(?i)\b(?:already|don['’]t|not going to|will not|won['’]t|cancelled|no longer|not needed|what if|if we|for example|maybe|might)\b",
                line,
            ):
                continue
            if turns and not (
                SPEECH.search(line)
                or OPEN_REQUEST.search(line)
                or COLLECTIVE.search(line)
                or actor_in(line)
                or re.match(
                    r"(?i)^(?:please|todo:|action:|[-*•]|(?:can|could|would) you please)\b",
                    line,
                )
            ):
                continue
            yield source, line


CHANGE = re.compile(
    r"(?i)\b(no rush|take (?:all )?your time|not confirmed|haven['’]t confirmed|deadline (?:has )?changed|new deadline|instead of|moved to|"
    r"postpon\w+|push(?:ed)? .{0,80}(?:back|out) to|as soon as possible|can we .+ before|not due|deadline is unclear)\b"
)
# Words shared by unrelated tasks. "Friday" or "have" never identifies a topic.
COMMON = set(VERBS.split("|")) | set(
    re.findall(
        r"\w+",
        """today tonight tomorrow yesterday monday tuesday wednesday thursday friday saturday
        sunday january february march april june july august september october november december
        morning afternoon evening week month will should would could their this that these those
        before after until from have with into when what then than them they your also just group
        team""",
    )
)


def topic(text: str) -> set[str]:
    return set(re.findall(r"[^\W\d_]{4,}", text.casefold())) - COMMON


def later_change(text: str, quotes: list[str], titles: list[str], index: int) -> str:
    """Return a later passage that moves this task's deadline, and only this task's.

    One change of plan belongs to the task it describes best. Matching on any shared
    word let a moved runbook erase the deadlines of every other task in the meeting.
    """
    terms = [topic(title) for title in titles]
    end = max(text.find(quote) + len(quote) for quote in quotes)
    for passage in re.split(r"\n+|(?<=[.!?])\s+", text[end:]):
        if not CHANGE.search(passage):
            continue
        words = topic(HEADER.sub("", passage))
        shared = [len(words & group) for group in terms]
        if shared[index] and shared[index] == max(shared):
            return passage.strip()
    return ""


FLEXIBLE = str.maketrans(
    {c: "['’‘]" for c in "'’‘"}
    | {c: '["“”]' for c in '"“”'}
    | {c: "[-–—]" for c in "-–—"}
)


def exact(text: str, quote: str) -> str:
    """Return the source's own characters for a quote whose punctuation was normalised."""
    if quote in text:
        return quote
    words = [
        "".join(
            c.translate(FLEXIBLE) if ord(c) in FLEXIBLE else re.escape(c) for c in word
        )
        for word in quote.split()
    ]
    match = re.search(r"\s+".join(words), text) if words else None
    return match[0] if match else ""
