"""Export of notes as PDF documents."""

from io import BytesIO

from fastapi.testclient import TestClient
from pypdf import PdfReader

from ..main import app


def test_download_paginated_literal_note():
    note = {
        "title": "Budget & next steps",
        "summary": "Élodie discussed the Q1 plan <review> & audit.",
        "day": "2027-01-04",
        "time": "14:02",
        "project": "Finch",
        "points": ["Decision · Freeze confirmed."],
        "items": [
            {
                "title": f"Check item {i}",
                "owner": "",
                "due": "Due 5 Jan 2027 · 10:59",
                "done": i % 2 == 0,
            }
            for i in range(25)
        ],
        "original": "Team: We need a plan.\n" * 60 + "End of transcript.",
    }
    with TestClient(app) as client:
        response = client.post("/export", json=note)
        assert response.status_code == 200
        assert response.headers["content-type"] == "application/pdf"
        assert "no-store" in response.headers["cache-control"]
        pages = PdfReader(BytesIO(response.content)).pages
        assert len(pages) >= 3
        texts = [p.extract_text() for p in pages]
        assert all(
            f"Page {i:02d}" in t and "Budget & next steps" in t
            for i, t in enumerate(texts, 1)
        )
        text = " ".join(texts)
        for phrase in [
            "Élodie",
            "<review> & audit.",
            "Freeze confirmed.",
            "Unassigned",
            "10:59",
            "Check item 24",
            "DONE",
            "OPEN",
            "End of transcript.",
        ]:
            assert phrase in text
        assert "&amp;" not in text
        assert (
            client.post("/export", json={**note, "original": "x" * 50001}).status_code
            == 422
        )
