"""The day of the meeting comes before everything else, tested with scripted readings.

Both transcripts were pasted without a date. oryx.txt only fits one day, so nobody is asked.
khanya.txt fits two days equally well, so the reviewer has to choose before any task is read.
"""

import asyncio

import pytest

from ..mira import meeting_day
from ..mira.extraction import MeetingDay
from ..mira.meeting_day import days, find_day
from .test_agent import Stream
from .test_reflection import (
    DECIDED,
    FOUND,
    KHANYA,
    KHANYA_TASKS,
    NOTHING,
    ORYX,
    Model,
    draft,
    meeting,
    organise,
    outcome,
)

PASTED = "2027-01-11"


def anchor(quote, date, lies):
    return {"quote": quote, "date": date, "lies": lies}


def clue(quote, means, today, weekday):
    return {"quote": quote, "means": means, "today": today, "weekday": weekday}


# Both transcripts call this Friday "next week", so they are from the week of 4 January 2027.
WEEK = anchor("next week Friday, 15 January", "2027-01-15", "next week")
YESTERDAY = clue(
    "we agreed yesterday",
    "Yesterday was a working day, so it was not a Monday",
    "is not",
    "Monday",
)
WEDNESDAY = clue(
    "workshops all day Wednesday", "Wednesday was still to come", "is before", "Wednesday"
)  # fmt: skip
THURSDAY = clue(
    "QA is running load tests on the payment switch all day Thursday",
    "Thursday was still to come",
    "is before",
    "Thursday",
)


PULL_REQUEST = {"what": "Kabelo's pull request", "due": "tomorrow morning"}
CERTIFICATE = {"what": "Lerato's certificate PR", "due": "tomorrow morning"}
QUEUE = {"what": "Bongani's webhook queue", "due": "Monday morning before 09:30"}
POSTER = {"what": "Evan's event poster", "due": "tonight"}


def reading(*clues, anchors=(WEEK,), source="record", promises=(PULL_REQUEST,)):
    return {
        "source": source,
        "anchors": list(anchors),
        "clues": list(clues),
        "promises": list(promises),
    }


ONLY_TUESDAY = reading(YESTERDAY, WEDNESDAY)
TUESDAY_OR_WEDNESDAY = reading(YESTERDAY, THURSDAY, promises=[QUEUE, CERTIFICATE])
UNDATED = reading(anchors=())
FRIDAY = clue("Happy Friday", "It was a Friday", "is", "Friday")
# Only remarks from the note count, so this one contains everything that the readings quote.
MIXED = "\n".join(
    [ORYX, THURSDAY["quote"], "Happy Friday, a word on Monday, 18 January"]
)


def find(model, note):
    return asyncio.run(find_day(model, "any", note))


def pair(*turns):
    """A model that is fast enough to read the note twice."""
    model = Model(*turns)
    model.quick = True
    return model


def count(answer, day=PASTED):
    """Return the days of the month that fit a reading."""
    note = meeting(day=day, reference="auto")
    return [int(d[-2:]) for d in days(MeetingDay.model_validate(answer), note)]


def test_the_day_is_found_before_any_task_is_read():
    model = Model(ONLY_TUESDAY, draft(*FOUND), NOTHING)
    events = organise(model, meeting(day=PASTED, reference="auto"))
    assert [e["type"] for e in events][:3] == ["reading", "thinking", "reference"]
    assert events[2]["date"] == "2027-01-05"
    # The explanation quotes the words that lead to this day.
    assert events[1]["answer"] == (
        "“next week Friday, 15 January” puts it in the week of Monday 4 January 2027. "
        "“workshops all day Wednesday”: Wednesday was still to come. "
        "“we agreed yesterday”: Yesterday was a working day, so it was not a Monday."
    )
    # The tasks are read with this day, and it is not asked.
    assert "anchors" in model.schemas[0] and "tasks" in model.schemas[1]
    assert "Tuesday 5 January 2027" in model.requests[1]["meeting"]["day"]
    result = events[-1]["draft"]
    assert result["referenceDate"] == "2027-01-05"
    assert result["meeting"] == {"why": events[1]["answer"]}
    assert outcome(events) == DECIDED


def test_an_open_day_is_asked_first_and_the_answer_starts_the_complete_analysis():
    model = Model(TUESDAY_OR_WEDNESDAY, draft(*KHANYA_TASKS), NOTHING)
    events = organise(model, meeting(KHANYA, day=PASTED, reference="auto"))
    assert [e["type"] for e in events] == ["reading", "thinking", "clarify"]
    question = events[-1]
    assert question["dates"] == ["2027-01-05", "2027-01-06"]
    # Bongani's Monday is the same for both days, so only Lerato's deadline depends on the answer.
    assert question["decides"] == "Lerato's certificate PR (“tomorrow morning”)"
    for quote in (WEEK["quote"], THURSDAY["quote"], YESTERDAY["quote"]):
        assert question["reason"].count(quote) == 1 and not question["excerpt"]
    assert len(model.requests) == 1
    # The answer is certain. All steps follow, and the day is not read again.
    events = organise(model, meeting(KHANYA, day="2027-01-06"))
    assert ["tasks" in schema for schema in model.schemas] == [False, True, False]
    assert "It is certain" in model.requests[1]["meeting"]["origin"]
    assert [e["type"] for e in events if e["type"] in {"reference", "clarify"}] == [
        "reference"
    ]
    assert events[-1]["draft"]["referenceDate"] == "2027-01-06"


def test_the_day_is_only_asked_if_a_deadline_depends_on_it():
    model = Model({**UNDATED, "promises": []}, draft(*FOUND), NOTHING)
    events = organise(model, meeting(day=PASTED, reference="auto"))
    assert not any(e["type"] == "clarify" for e in events)
    # Without a clue, the draft keeps the day the note was pasted.
    assert events[-1]["draft"]["referenceDate"] == PASTED
    assert "meeting" not in events[-1]["draft"]


@pytest.mark.parametrize(
    "clues, left",
    [
        ([], [4, 5, 6, 7, 8, 9, 10]),
        ([YESTERDAY], [5, 6, 7, 8, 9, 10]),
        ([YESTERDAY, THURSDAY], [5, 6]),
        ([YESTERDAY, WEDNESDAY], [5]),
        ([clue("I checked it on Monday", "", "is after", "Monday"), THURSDAY], [5, 6]),
        ([clue("Happy Wednesday!", "", "is", "Wednesday")], [6]),
        ([clue("ran it over the weekend", "", "is not", "the weekend")], [4, 5, 6, 7, 8]),
        # The Monday that is still to come belongs to the next week.
        ([clue("by Monday", "", "is before", "Monday"), WEDNESDAY], [5]),
        ([clue("some day", "", "unknown", "Friday"), WEDNESDAY], [4, 5]),
        # If two remarks contradict each other, the days that fit the most of them are left.
        ([WEDNESDAY, THURSDAY, clue("today", "", "is", "Wednesday")], [4, 5, 6]),
    ],
)  # fmt: skip
def test_the_days_that_fit_the_remarks_are_counted(clues, left):
    assert count(reading(*clues)) == left


@pytest.mark.parametrize(
    "words, left",
    [
        ([anchor("Tuesday, 5 January 2027", "2027-01-05", "today")], [5]),
        ([anchor("tomorrow, the 6th", "2027-01-06", "tomorrow")], [5]),
        ([anchor("yesterday, 4 January", "2027-01-04", "yesterday")], [5]),
        # The week that most of the dates agree on counts.
        ([WEEK, anchor("Monday, 18 January", "2027-01-18", "next week"), {**WEEK, "date": "2027-01-14"}], [4, 5, 6, 7, 8, 9, 10]),
        # These words don't say how far away the date is, or don't name one.
        ([anchor("by Thursday, 7 January", "2027-01-07", "not said")], [11, 8, 7, 6, 5, 10, 9]),
        ([anchor("next week Friday", "2027-01-15", "next week")], [11, 8, 7, 6, 5, 10, 9]),
        ([anchor("31 June", "2027-06-31", "today")], [11, 8, 7, 6, 5, 10, 9]),
    ],
)  # fmt: skip
def test_dates_with_a_distance_fix_the_week_or_the_day(words, left):
    assert count(reading(anchors=words)) == left


def test_an_undated_note_is_at_most_a_week_old():
    # A note is never pasted before the meeting. The paste day comes first, weekends come last.
    assert count(UNDATED) == [11, 8, 7, 6, 5, 10, 9]
    # The next Friday lies ahead on every other day, so only Friday itself is ruled out.
    friday = clue("by Friday", "Friday was still to come", "is before", "Friday")
    assert count(reading(friday, anchors=())) == [11, 7, 6, 5, 10, 9]
    _, question, _ = find(Model(UNDATED), meeting(day=PASTED, reference="auto"))
    assert question["dates"] == ["2027-01-11", "2027-01-08", "2027-01-07"]
    assert question["reason"] == "The note doesn’t say which day it was."


def test_the_evidence_is_short_and_ends_on_a_whole_word():
    note = meeting(MIXED, day="2027-01-13", reference="selected")

    def reason(*clues):
        return find(Model(reading(*clues)), note)[1]["reason"]

    # Of two remarks that show the same, the shorter one is quoted.
    longer = {**WEDNESDAY, "quote": "client onboarding " + WEDNESDAY["quote"]}
    shown = reason(longer, WEDNESDAY, YESTERDAY)
    assert WEDNESDAY["quote"] in shown and "client onboarding" not in shown
    wordy = {**WEDNESDAY, "quote": "word " * 32, "means": "word " * 32}
    shown = reason(wordy)
    assert 480 < len(shown) <= 500 and shown.endswith("word …")


def test_a_list_that_was_just_typed_needs_no_question():
    note = meeting("Call the bank tomorrow. Buy paint.", day=PASTED, reference="auto")
    typed = {**UNDATED, "source": "own list"}
    dated, question, _ = find(Model(typed), note)
    assert dated.date.isoformat() == PASTED and not question


def test_a_selected_day_is_only_questioned_if_a_date_in_the_note_excludes_it():
    def ask(answer, day):
        return find(Model(answer), meeting(day=day, reference="selected"))[1]

    question = ask(ONLY_TUESDAY, "2027-01-13")
    assert question["dates"] == ["2027-01-05"]
    assert question["reason"].startswith(
        "You chose Wednesday 13 January 2027, but the note points to Tuesday 5 January 2027. “next week"
    )
    assert not ask(ONLY_TUESDAY, "2027-01-05")
    assert not ask(TUESDAY_OR_WEDNESDAY, "2027-01-06")
    # Remarks without a date can't outweigh the reviewer's choice.
    assert not ask(reading(WEDNESDAY, anchors=()), "2027-01-13")


def test_a_confirmed_day_is_not_read_again():
    note, model = meeting(day="2027-01-06"), Model()
    assert find(model, note) == (note, None, None) and not model.requests


def test_only_remarks_from_the_note_count():
    def found(*clues, **more):
        note = meeting(day=PASTED, reference="auto")
        return find(Model(reading(YESTERDAY, *clues, **more)), note)[0].date.isoformat()

    # Models occasionally quote an example from the instructions.
    assert found(WEDNESDAY, FRIDAY) == "2027-01-05"
    march = anchor("next week Tuesday, 9 March", "2027-03-09", "next week")
    assert found(WEDNESDAY, anchors=[WEEK, march]) == "2027-01-05"
    # A quote can be shortened and start with the name of the speaker.
    short = "Devin: I have client onboarding ... all day Wednesday"
    assert found({**WEDNESDAY, "quote": short}) == "2027-01-05"


def test_a_single_day_needs_two_readings():
    note = meeting(MIXED, day=PASTED, reference="auto")
    model = pair(ONLY_TUESDAY, ONLY_TUESDAY)
    dated, question, _ = find(model, note)
    assert dated.date.isoformat() == "2027-01-05" and not question
    assert len(model.requests) == 2
    # Two readings that leave several days open agree if they share them.
    model = pair(TUESDAY_OR_WEDNESDAY, reading(THURSDAY))
    assert find(model, note)[1]["dates"] == ["2027-01-05", "2027-01-06"]
    assert len(model.requests) == 2


@pytest.mark.parametrize(
    "first, second, shown",
    [
        ([QUEUE, CERTIFICATE], [], "Lerato's certificate PR (“tomorrow morning”)"),
        # One of the two readings is enough.
        ([], [CERTIFICATE], "Lerato's certificate PR (“tomorrow morning”)"),
        ([QUEUE], [CERTIFICATE], "Lerato's certificate PR (“tomorrow morning”)"),
        # The calendar can't read these words, so they count.
        ([QUEUE, {"what": "Hennie se lokaal", "due": "vrydag"}], [], "Hennie se lokaal (“vrydag”)"),
        # Work that only one reading lists is left out if both of them list something else.
        ([CERTIFICATE], [POSTER, CERTIFICATE], "Lerato's certificate PR (“tomorrow morning”)"),
        # Three are named and the others counted.
        (
            [{"what": name, "due": "tomorrow"} for name in ("Poster", "Snacks", "Logo", "Room", "Text")],
            [],
            "Poster (“tomorrow”), Snacks (“tomorrow”), Logo (“tomorrow”) and 2 more",
        ),
        # The day is also asked if both days lead to the same deadline.
        ([QUEUE], [], "Bongani's webhook queue (“Monday morning before 09:30”)"),
        ([], [], None),
    ],
)  # fmt: skip
def test_the_question_names_the_work_that_depends_on_the_day(first, second, shown):
    note = meeting(KHANYA, day=PASTED, reference="auto")
    both = [reading(YESTERDAY, THURSDAY, promises=p) for p in (first, second)]
    question = find(pair(*both), note)[1]
    assert (question and question["decides"]) == shown


def test_long_names_do_not_break_the_question():
    note = meeting(KHANYA, day=PASTED, reference="auto")
    long = [{"what": "word " * 15 + str(n), "due": "tomorrow"} for n in range(5)]
    both = [reading(YESTERDAY, THURSDAY, promises=long)] * 2
    shown = find(pair(*both), note)[1]["decides"]
    # The page accepts 200 characters.
    assert len(shown) <= 200 and shown.endswith(" … and 2 more")


def test_a_third_reading_settles_a_difference():
    note = meeting(MIXED, day=PASTED, reference="auto")
    model = pair(TUESDAY_OR_WEDNESDAY, ONLY_TUESDAY, ONLY_TUESDAY)
    dated, question, _ = find(model, note)
    assert dated.date.isoformat() == "2027-01-05" and not question
    told = model.requests[2]
    assert told["readings"] == [TUESDAY_OR_WEDNESDAY, ONLY_TUESDAY]
    assert told["things_to_check"] == ["The readings do not lead to the same days."]
    # A day that only the third reading leads to is not certain, so the reviewer is asked.
    model = pair(TUESDAY_OR_WEDNESDAY, ONLY_TUESDAY, reading(FRIDAY))
    assert find(model, note)[1]["dates"] == ["2027-01-08", "2027-01-05", "2027-01-06"]
    # The same applies if the third reading fails.
    model = pair(TUESDAY_OR_WEDNESDAY, ONLY_TUESDAY, ValueError("offline"))
    assert find(model, note)[1]["dates"] == ["2027-01-05", "2027-01-06"]


def test_a_reading_that_contradicts_the_calendar_is_checked_again():
    note = meeting(MIXED, day=PASTED, reference="auto")
    monday = anchor("Monday, 18 January", "2027-01-18", "this week")
    torn = reading(YESTERDAY, WEDNESDAY, anchors=[WEEK, monday])
    model = pair(torn, torn, ONLY_TUESDAY)
    find(model, note)
    told = model.requests[2]["things_to_check"]
    assert "No day fits all of the dates" in told[0]
    assert '"Monday, 18 January" lies this week from 2027-01-18' in told[0]


def test_an_unusable_answer_is_requested_again():
    note = meeting(day=PASTED, reference="auto")
    model = Model(Stream('{"source": "record", "anchors": ['), ONLY_TUESDAY)
    dated, question, _ = find(model, note)
    assert dated.date.isoformat() == "2027-01-05" and not question


@pytest.mark.parametrize("slow", [False, True])
def test_the_day_is_searched_by_rule_if_the_model_fails(slow, monkeypatch):
    model = Model(ValueError("offline"), ValueError("offline"))
    if slow:
        monkeypatch.setattr(meeting_day, "PATIENCE", 0.01)

        async def wait(**request):
            await asyncio.sleep(1)

        model.create = wait
    note, question, found = find(model, meeting(ORYX, day="2026-12-26", reference="auto"))  # fmt: skip
    assert not found and note.date.isoformat() == "2026-12-26"
    assert question["dates"][0] == "2027-01-04"
