"""No test may reach a real model or a real database. Keys in .env.local would cost money
or change saved work. Only the emulator counts, and that runs on this computer."""

import pytest


@pytest.fixture(autouse=True)
def nothing_real(monkeypatch):
    for name in ("DEEPSEEK", "OPENROUTER", "GEMINI"):
        monkeypatch.delenv(f"{name}_API_KEY", raising=False)
    for name in (
        "FIRESTORE_PROJECT_ID",
        "GOOGLE_APPLICATION_CREDENTIALS",
        "MIRA_WIF_PROVIDER",
    ):
        monkeypatch.delenv(name, raising=False)
