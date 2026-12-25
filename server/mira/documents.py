"""Render a single note in memory. Only literal text reaches the PDF layout."""

from datetime import date
from io import BytesIO
from pathlib import Path
from typing import Annotated
from unicodedata import name, normalize
from xml.sax.saxutils import escape

import reportlab
from pydantic import Field
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    CondPageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .extraction import Schema

FONTS = Path(reportlab.__file__).parent / "fonts"
for face, file in (("Book", "Vera.ttf"), ("Bold", "VeraBd.ttf")):
    pdfmetrics.registerFont(TTFont(face, str(FONTS / file)))
GLYPHS = pdfmetrics.getFont("Book").face.charToGlyph

INK, MUTED, ACCENT, LINE = [
    HexColor(c) for c in ("#221E37", "#58566F", "#6142CA", "#E3DFEF")
]
WIDTH, HEIGHT = A4
MARGIN = 46
BODY = WIDTH - 2 * MARGIN - 12


class Item(Schema):
    title: str = Field(min_length=1, max_length=300)
    owner: str = Field(max_length=80)
    due: str = Field(max_length=60)
    done: bool
    description: str = Field(default="", max_length=500)


class Document(Schema):
    title: str = Field(min_length=1, max_length=120)
    day: date
    time: str = Field(max_length=5)
    project: str = Field(max_length=40)
    summary: str = Field(max_length=50_000)
    points: list[Annotated[str, Field(max_length=500)]] = Field(max_length=12)
    items: list[Item] = Field(max_length=100)
    original: str = Field(max_length=50_000)


def literal(value):
    # ReportLab parses paragraph markup. Escape it, and name symbols outside
    # the bundled typeface rather than printing missing-glyph boxes.
    text = "".join(
        c if ord(c) in GLYPHS else "[" + name(c, "symbol").lower() + "]"
        for c in normalize("NFC", " ".join(value.split()))
        if c not in "\ufe0f\u200d"
    )
    return text


def line(value, size=10, colour=INK, bold=False, **options):
    return Paragraph(
        escape(literal(value)),
        ParagraphStyle(
            "Note",
            fontName="Bold" if bold else "Book",
            fontSize=size,
            leading=size * 1.48,
            textColor=colour,
            spaceAfter=4,
            **options,
        ),
    )


def stationery(canvas, doc):
    canvas.saveState()
    x, y = MARGIN + 6, HEIGHT - 49
    canvas.setFillColor(ACCENT)
    star = canvas.beginPath()
    star.moveTo(x + 11, y + 11)
    for a, b, c, d in [
        (11, 1, 22, 0),
        (12, 0, 11, -11),
        (10, -1, 0, 0),
        (10, 1, 11, 11),
    ]:
        star.curveTo(x + a, y + b, x + a, y + b, x + c, y + d)
    canvas.drawPath(star, stroke=0, fill=1)
    canvas.setFillColor(INK)
    canvas.setFont("Bold", 15)
    canvas.drawString(x + 29, y - 5, "Mira")
    canvas.setFont("Bold", 8)
    canvas.setFillColor(MUTED)
    canvas.drawRightString(WIDTH - x, y - 3, "NOTES    /    ACTIONS")
    canvas.setStrokeColor(LINE)
    canvas.line(x, y - 22, WIDTH - x, y - 22)
    canvas.line(x, 53, WIDTH - x, 53)
    canvas.setFont("Book", 8)
    canvas.drawString(x, 35, doc.title[:52] + ("…" if len(doc.title) > 52 else ""))
    canvas.drawRightString(WIDTH - x, 35, f"Page {doc.page:02d}")
    canvas.restoreState()


def section(title):
    return line(title, 13, INK, True, spaceBefore=14, keepWithNext=True)


def render(note: Document) -> bytes:
    out = BytesIO()
    doc = SimpleDocTemplate(
        out,
        pagesize=A4,
        title=literal(note.title),
        author="Mira",
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=85,
        bottomMargin=65,
    )
    stamp = note.day.strftime("%d %B %Y").lstrip("0")
    meta = "   ·   ".join(filter(None, [note.project, stamp, note.time]))
    story = [line(meta, 9, ACCENT, True), line(note.title, 24, INK, True), Spacer(1, 5)]
    if note.summary:
        story.append(line(note.summary, 11, MUTED))
    if note.points:
        story.append(section("Key points"))
        for i, point in enumerate(note.points, 1):
            story.append(
                line(
                    point,
                    10,
                    MUTED,
                    leftIndent=20,
                    bulletText=f"{i:02d}",
                    bulletFontName="Bold",
                    bulletFontSize=8,
                    bulletColor=ACCENT,
                    spaceBefore=4,
                )
            )
    done = sum(item.done for item in note.items)
    story.append(section("Action items"))
    if note.items:
        story.append(
            line(
                f"{len(note.items) - done} open    /    {done} completed",
                9,
                MUTED,
                keepWithNext=True,
            )
        )
    else:
        story.append(line("No action items recorded.", 10, MUTED))
    for i, item in enumerate(note.items, 1):
        action = [line(item.title, 10, INK, True)]
        if item.description:
            action.append(line(item.description, 9, MUTED))
        action.append(
            line(
                f"{item.owner or 'Unassigned'}    ·    {item.due or 'No due date'}",
                9,
                MUTED,
            )
        )
        status = line(
            "DONE" if item.done else "OPEN",
            8,
            HexColor("#10755C") if item.done else ACCENT,
            True,
            alignment=2,
        )
        row = Table(
            [[line(f"{i:02d}", 9, MUTED), action, status]],
            colWidths=[30, BODY - 84, 54],
            splitInRow=1,
        )
        row.setStyle(
            TableStyle(
                [
                    ("LINEABOVE", (0, 0), (-1, 0), 0.5, LINE),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 10),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ]
            )
        )
        story.append(row)
    if note.original:
        source = [line(s, 10, MUTED) for s in note.original.splitlines() if s.strip()]
        # Move the whole section if it would leave only the end on a fresh page.
        height = 42
        for paragraph in source:
            height += paragraph.wrap(BODY, HEIGHT)[1] + 4
            if height > 540:
                break
        story.extend(
            [CondPageBreak(min(height, 540)), section("Original note"), *source]
        )
    doc.build(story, onFirstPage=stationery, onLaterPages=stationery)
    return out.getvalue()
