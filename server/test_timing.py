"""Synthetic, deterministic timestamp and deadline regressions."""

from datetime import date

import pytest
from pydantic import ValidationError

from .mira.extraction import Action, Extraction, NoteInput, verified
from .mira.extractive import fallback
from .mira.timing import resolve_due

DAY = date(2026, 12, 31)


@pytest.mark.parametrize(
    "phrase, day, clock",
    [
        ("tomorrow at 14:30", "2027-01-01", "14:30"),
        ("Friday by 3:15 pm", "2027-01-01", "15:15"),
        ("at 3 p.m. on Friday", "2027-01-01", "15:00"),
        ("by 12am tomorrow", "2027-01-01", "00:00"),
        ("tomorrow at 12:15 PM", "2027-01-01", "12:15"),
        ("today by 16h05", "2026-12-31", "16:05"),
        ("on 8 January 2027 at noon", "2027-01-08", "12:00"),
        ("2027-01-01 00:00", "2027-01-01", "00:00"),
        ("in two hours", "2027-01-01", "01:45"),
        ("in 35 minutes", "2027-01-01", "00:20"),
        ("in three days at 09:12", "2027-01-03", "09:12"),
        ("by Friday", "2027-01-01", None),
        ("at 17:30", "", "17:30"),
        ("tomorrow at 25:90", "", None),
        ("next week", "", None),
    ],
)
def test_quoted_timing(phrase, day, clock):
    quote = f"Jo will send the report {phrase}."
    assert resolve_due(phrase, quote, DAY, "23:45") == (day, clock)


def test_source_checks_do_not_borrow_reference_times_or_speaker_offsets():
    assert resolve_due("in 2 hours", "Call in 2 hours", DAY, None) == ("", None)
    quote = "02:28 - Evan de Vries\nI'll post the update tomorrow."
    assert resolve_due("tomorrow", quote, DAY, "15:30") == ("2027-01-01", None)
    assert resolve_due("02:28", quote, DAY, "15:30") == ("", None)
    assert resolve_due("tomorrow at 14:30", quote, DAY, "15:30") == ("", None)
    assert resolve_due("Friday", "Send it Friday. We met at 8am.", DAY, None) == (
        "2027-01-01",
        None,
    )


def test_clipped_deadline_recovers_only_an_adjacent_time_and_retains_quotes():
    quote = "Amina will send the report tomorrow"
    text = quote + " at 14:30. Reviewers will meet at 16:00."
    action = Action(
        title="Send the report by tomorrow at 14:30",
        excerpt=quote,
        owner="Amina",
        due="tomorrow",
    )
    draft = Extraction(title="Follow up", summary="Actions", tasks=[action])
    result = verified(draft, NoteInput(text=text, date=DAY.isoformat(), time="09:25"))[
        "tasks"
    ][0]
    assert result["excerpt"] == quote + " at 14:30"
    assert result["title"] == "Send the report"
    assert (result["date"], result["time"]) == ("2027-01-01", "14:30")


def test_distinct_hours_do_not_merge_and_date_only_clients_still_work():
    text = "Amina will submit the report today at 09:30. Amina will submit the report today at 2:30 pm."
    tasks = fallback(NoteInput(text=text, date=DAY.isoformat()))["tasks"]
    assert [t["time"] for t in tasks] == ["09:30", "14:30"]
    assert all(t["date"] == DAY.isoformat() for t in tasks)


def test_missing_and_uncertain_days_prompt_review():
    text = "Send the report by 10am."
    task = Action(title="Send the report", excerpt=text, due="by 10am", owner=None)
    draft = Extraction(title="Follow up", summary="Actions", tasks=[task])
    note = NoteInput(text=text, date=DAY.isoformat(), time="09:25")
    item = verified(draft, note)["tasks"][0]
    assert item["time"] == "10:00" and not item["date"] and item["check"]
    task.uncertain = "date"
    unclear = verified(draft, note)["tasks"][0]
    assert not unclear.get("time") and not unclear["date"] and unclear["check"]


@pytest.mark.parametrize("bad", ["24:00", "9:30", "13:72", "14:30Z"])
def test_invalid_reference_time_is_rejected(bad):
    with pytest.raises(ValidationError):
        NoteInput(text="Call Sam.", date=DAY.isoformat(), time=bad)
