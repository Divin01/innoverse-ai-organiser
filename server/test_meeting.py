"""Held-out, synthetic multi-speaker cases. No recordings or customer text."""

from .mira.extraction import (
    Action,
    Audit,
    Extraction,
    NoteInput,
    Question,
    apply_audit,
    uncovered_promises,
    verified,
)
from .mira.extractive import fallback
from .mira.intent import commitment
from .mira.intent_weights import WEIGHTS
from .mira.meeting import get_turns
from .train_intent import train


def note(text):
    return NoteInput(text=text, date="2026-12-31")


def action(
    source, quote, *, owner=None, timing=None, ask=None, title="Confirm the order"
):
    task = Action(title=title, owner=owner, excerpt=quote, due=timing, ask=ask)
    return verified(
        Extraction(title="Follow up", summary="Open items", tasks=[task]), note(source)
    )["tasks"][0]


def test_first_person_is_the_speaker_even_when_recipient_is_named():
    quote = "I'll send the draft to Mo tomorrow."
    source = f"00:02 - Mo Lee\nHello\n\n01:23 - Hugo de Vries\nRight, okay. {quote}"
    t = action(source, quote, owner="Mo", timing="tomorrow")
    assert t["owner"] == t["speaker"] == "Hugo de Vries"
    assert t["date"] == "2027-01-01" and t["timestamp"] == "01:23"
    assert t["check"]


def test_delegation_beats_speaker():
    quote = "Mo, can you please review the proposal?"
    text = f"Mo Lee: Hello\nJules Smith: {quote}"
    t = action(text, quote)
    assert t["owner"] == "Mo Lee" and t["speaker"] == "Jules Smith"


def test_unidentified_speaker_stays_unassigned():
    quote = "I'll order the supplies."
    text = f"00:04 - Zee Blue\nHi\n01:02 - Unidentified Speaker\n{quote}"
    t = action(text, quote, owner="Zee")
    assert not t["owner"] and not t["speaker"] and t["check"]
    assert t["timestamp"] == "01:02"


def test_dont_resolve_duplicate_names_or_group_goals():
    text = "Sam Li: Morning.\nSam Potts: Hello.\nUma Grey: Sam will post the article. We need to contact five reviewers."
    assert not action(text, "Sam will post the article.", owner="Sam")["owner"]
    assert not action(text, "We need to contact five reviewers.", owner="Uma Grey")[
        "owner"
    ]


def test_same_sentence_second_verb_and_relaxed_deadline():
    text = "01:49 - Oscar Li\nI'll create the poster by tonight and send the invitation to Jules.\n02:45 - Eva Grant\nNo rush on the poster."
    a = action(
        text,
        "I'll create the poster by tonight",
        timing="tonight",
        title="Create the poster",
    )
    assert a["owner"] == "Oscar Li" and not a["date"] and a["check"]
    assert action(text, "send the invitation to Jules.")["owner"] == "Oscar Li"
    assert [q["field"] for q in a["ask"]] == ["deadline"]
    assert "No rush on the poster" in a["ask"][0]["why"]
    # A model that already understood "no rush" is not overruled by the old wording.
    b = action(text, "I'll create the poster by tonight", title="Create the poster")
    assert not b["date"] and b["check"] and not b.get("ask")
    # Nor does it get to ask about something the source already proves.
    doubt = Question(field="owner", question="Who is this?", why="Unsure", options=[])
    c = action(text, "send the invitation to Jules.", ask=doubt)
    assert c["owner"] == "Oscar Li" and not c.get("ask")


def test_ambiguous_quote_does_not_select_a_speaker():
    text = "Ben: I'll buy the paint.\nBrenda: I'll buy the paint."
    t = action(text, "I'll buy the paint.", owner="Brenda")
    assert not t["owner"] and not t["speaker"] and t["check"]


def test_second_commitment_and_unnamed_speaker_recovered():
    text = "08:19 - Zara Cole\nI'll check the budget tomorrow and send the totals to Finn.\n08:41 - Unidentified Speaker\nI'll book the room."
    promises = uncovered_promises(text, [])
    assert [p.title for p in promises] == [
        "Check the budget",
        "Send the totals to Finn",
        "Book the room",
    ]
    assert not uncovered_promises(text + "\n09:03 - Zara Cole\nCancel the booking.", [])
    assert not uncovered_promises(text, promises)


def test_exact_project_and_insight_validation():
    n = note("Project: Finch\nJo Lim: We decided to use the north gate.")
    assert len(get_turns(n.text)) == 1
    a = Audit(
        project="Fiction",
        revisions=[],
        missed=[],
        highlights=[],
        insights=[
            {"kind": "Risk", "text": "Weather", "excerpt": "never mentioned"},
            {
                "kind": "Decision",
                "text": "Use the north gate",
                "excerpt": "We decided to use the north gate.",
            },
        ],
    )
    out = apply_audit(Extraction(title="Meeting", summary="Venue", tasks=[]), a, n)
    assert not out["project"]
    assert [insight["kind"] for insight in out["insights"]] == ["Decision"]


def test_extract_only_classifier():
    assert train() == WEIGHTS
    assert commitment("I'll email the designer tomorrow.") > commitment(
        "Can you see my screen?"
    )
    assert not fallback(
        note(
            "01:20 - Lara Fox\nHello! Can you hear me?\n01:30 - Pat Silva\nWe might change the venue."
        )
    )["tasks"]
    out = fallback(
        note(
            "Project: Nova\n01:20 - Lara Fox\nI'll send the slides to Pat tomorrow.\n01:30 - Pat Silva\nI need to book a rehearsal."
        )
    )
    assert out["mode"] == "extractive" and out["project"] == "Nova"
    assert [(item["owner"], item["date"]) for item in out["tasks"]] == [
        ("Lara Fox", "2027-01-01"),
        ("Pat Silva", ""),
    ]
