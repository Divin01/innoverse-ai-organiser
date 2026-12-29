"""Resolve quoted deadlines to local dates and times. Missing times stay empty."""

import re
from datetime import date, datetime, time, timedelta

from .meeting import HEADER

NUMBERS = [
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
COUNT = r"\d{1,3}|" + "|".join(NUMBERS[1:])
DURATION = rf"in ({COUNT}) (hours?|hrs?|minutes?|mins?)"
MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
WEEKDAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)day"
ORDINAL = r"\d{1,2}(?:st|nd|rd|th)?"
NAMED = rf"(?:{MONTH} {ORDINAL}|{ORDINAL} {MONTH})"
DATED = rf"(?:\d{{4}}-\d\d-\d\d|{NAMED},? \d{{4}})"
# A weekday with a date, such as "Thursday, 7 January", is a single deadline.
SPOKEN = rf"(?:next week |this |next )?{WEEKDAY},? (?:the )?(?:{DATED}|{NAMED})"
PAIRED = re.compile(
    rf"(?:next week |this |next )?(?P<weekday>{WEEKDAY}),? (?:the )?(?P<day>{DATED}|{NAMED})"
)
NEXT_WEEK = rf"(?:next week(?: on)? {WEEKDAY}|{WEEKDAY} next week)"
DAY = (
    rf"(?:{SPOKEN}|{NEXT_WEEK}(?: (?:morning|afternoon|evening))?|"
    rf"(?:today|tomorrow|the day after tomorrow)(?: (?:morning|afternoon|evening))?(?:, {WEEKDAY})?|"
    rf"tonight|next week|(?:this |next )?{WEEKDAY}(?: (?:morning|afternoon|evening))?|{DATED}|{NAMED}|in \w+ (?:days?|weeks?))"
)
CLOCK = (
    r"(?:noon|midnight|(?:0?[1-9]|1[0-2])(?::[0-5]\d)?[ \t]*[ap]\.?m\.?|"
    r"(?:[01]?\d|2[0-3])[:h][0-5]\d)"
)
# A continuous phrase within one line, with the day and the time in either order.
PHRASE = (
    rf"(?:(?:due )?(?:before|by|on|at|due) )?(?:"
    rf"{DAY}(?:,? (?:at |by |before )?{CLOCK})?|{CLOCK}(?:,? (?:on |by )?{DAY})?|"
    rf"{DURATION}|as soon as possible|before \w+)"
)
# Periods without an exact day.
VAGUE = re.compile(
    r"\b(?:(?:next|this|coming) (?:week|month|quarter|year)|soon|asap|as soon as possible|sometime|eventually|whenever|later)\b",
    re.IGNORECASE,
)
TIMING = re.compile(rf"(?<![\w:]){PHRASE}(?![\w:]|\s*[ap]\.?m\b)", re.IGNORECASE)
ENDING = re.compile(rf"\s+({PHRASE})$", re.IGNORECASE)


WEEKDAYS = [
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
]


def number(value: str) -> int:
    return int(value) if value.isdigit() else NUMBERS.index(value)


def deadline(phrase: str, anchor: date) -> str:
    """Resolve a phrase to an ISO date. Ambiguous phrases return an empty string.

    A month and day without a year refer to their next occurrence.
    """
    value = re.sub(
        r"^(?:due\s+)?(?:by|on|due|before the end of|end of)\s+",
        "",
        phrase.lower().strip(" .,"),
    )
    if value.startswith("before "):
        target = deadline(value.removeprefix("before "), anchor)
        if not target or target <= anchor.isoformat():
            return ""
        return (date.fromisoformat(target) - timedelta(days=1)).isoformat()
    paired = PAIRED.fullmatch(value)
    if paired:
        target = deadline(paired["day"], anchor)
        if (
            not target
            or WEEKDAYS[date.fromisoformat(target).weekday()] != paired["weekday"]
        ):
            return ""
        return target
    if re.fullmatch(rf"{NEXT_WEEK}(?: (?:morning|afternoon|evening))?", value):
        index = WEEKDAYS.index(re.search(WEEKDAY, value)[0])
        monday = anchor - timedelta(days=anchor.weekday())
        return (monday + timedelta(days=7 + index)).isoformat()
    relative = re.fullmatch(
        rf"(today|tomorrow|the day after tomorrow)(?: (?:morning|afternoon|evening))?(?:, ({WEEKDAY}))?",
        value,
    )
    if relative:
        value = relative[1]
    offset = {"today": 0, "tonight": 0, "tomorrow": 1, "the day after tomorrow": 2}.get(
        value
    )
    # A weekday refers to its next occurrence, including the day of the note.
    weekday = re.sub(r" (morning|afternoon|evening)$", "", value.removeprefix("this "))
    if weekday in WEEKDAYS:
        offset = (WEEKDAYS.index(weekday) - anchor.weekday()) % 7
    days = re.fullmatch(
        rf"in ({COUNT}) (day|week)s?",
        value,
    )
    if days:
        count = number(days[1])
        offset = count * (7 if days[2] == "week" else 1)
    try:
        if offset is not None:
            resolved = anchor + timedelta(days=offset)
            if relative and relative[2] and WEEKDAYS[resolved.weekday()] != relative[2]:
                return ""
            return resolved.isoformat()
        if re.fullmatch(NAMED, value):
            for year in (anchor.year, anchor.year + 1):
                candidate = deadline(f"{value} {year}", anchor)
                if candidate and candidate >= anchor.isoformat():
                    return candidate
            return ""
        value = re.sub(r"(\d)(?:st|nd|rd|th)\b", r"\1", value.replace(",", ""))
        for pattern in ("%Y-%m-%d", "%d %B %Y", "%B %d %Y", "%d %b %Y", "%b %d %Y"):
            try:
                return datetime.strptime(value, pattern).date().isoformat()
            except ValueError:
                continue
    except OverflowError:
        pass
    return ""


def nearest(day: date, weekday: str) -> str:
    gap = (WEEKDAYS.index(weekday) - day.weekday() + 3) % 7 - 3
    return (day + timedelta(days=gap)).isoformat()


def weekday_clash(phrase: str, anchor: date) -> list[str]:
    """Return both possible dates if a weekday doesn't match its date."""
    match = PAIRED.search(phrase.casefold())
    target = deadline(match["day"], anchor) if match else ""
    if not target:
        return []
    meant = nearest(date.fromisoformat(target), match["weekday"])
    return [target, meant] if meant != target else []


def clock_value(value: str) -> str:
    if value in ("noon", "midnight"):
        return "12:00" if value == "noon" else "00:00"
    digits = value.replace("h", ":").replace(".", "").replace(" ", "").replace("\t", "")
    hour, _, minute = digits.removesuffix("am").removesuffix("pm").partition(":")
    h = int(hour)
    if digits.endswith(("am", "pm")):
        h = h % 12 + (12 if digits.endswith("pm") else 0)
    return f"{h:02d}:{minute or '00'}"


def resolve_due(
    phrase: str, excerpt: str, anchor: date, reference: str | None
) -> tuple[str, str | None]:
    """Resolve a deadline quoted in the excerpt, including adjacent words the quote left out."""
    source = HEADER.sub("", excerpt).casefold()
    value = phrase.casefold().strip(" .,")
    if not value or not re.search(rf"(?<!\w){re.escape(value)}(?!\w)", source):
        return "", None
    matches = [
        match[0]
        for match in TIMING.finditer(source)
        if re.search(rf"(?<!\w){re.escape(value)}(?!\w)", match[0])
    ]
    if len(matches) == 1 and len(matches[0]) > len(value):
        value = matches[0].rstrip(".")
    duration = re.fullmatch(DURATION, value)
    if duration:
        if not reference:
            return "", None
        minutes = number(duration[1]) * (60 if duration[2].startswith("h") else 1)
        try:
            end = datetime.combine(anchor, time.fromisoformat(reference)) + timedelta(
                minutes=minutes
            )
            return end.date().isoformat(), end.strftime("%H:%M")
        except OverflowError:
            return "", None
    if not TIMING.fullmatch(value):
        return deadline(value, anchor), None
    clock = re.search(rf"\b{CLOCK}\b", value)
    if not clock:
        return deadline(value, anchor), None
    day = re.search(DAY, value)
    due = deadline(day[0], anchor) if day else ""
    time_str = clock_value(clock[0])
    # Deadlines are inclusive, so "before 16:00" becomes 15:59.
    if due and value[: clock.start()].endswith("before "):
        try:
            last = datetime.fromisoformat(f"{due}T{time_str}") - timedelta(minutes=1)
            return last.date().isoformat(), last.strftime("%H:%M")
        except OverflowError:
            return "", None
    return due, time_str


def action_title(
    title: str, due: str, clock: str | None, anchor: date, reference: str | None
) -> str:
    """Remove a deadline from the title if it matches the deadline of the task."""
    suffix = ENDING.search(title.rstrip(".!"))
    if not suffix or not due:
        return title
    stem = title[: suffix.start()].rstrip(" ,")
    if len(stem.split()) < 2:
        return title
    day, at = resolve_due(suffix[1], suffix[1], anchor, reference)
    return stem if day == due and (not at or at == clock) else title
