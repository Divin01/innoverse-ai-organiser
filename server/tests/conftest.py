"""Shared setup. Tests run without API keys, and the database is the local emulator."""

import pytest


@pytest.fixture(autouse=True)
def no_external_services(monkeypatch):
    for name in ("DEEPSEEK", "OPENROUTER", "GEMINI"):
        monkeypatch.delenv(f"{name}_API_KEY", raising=False)
    for name in (
        "FIRESTORE_PROJECT_ID",
        "GOOGLE_APPLICATION_CREDENTIALS",
        "MIRA_WIF_PROVIDER",
    ):
        monkeypatch.delenv(name, raising=False)
