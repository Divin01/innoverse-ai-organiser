"""No test may reach a real model. A key in .env.local would otherwise cost money."""

import pytest


@pytest.fixture(autouse=True)
def no_real_models(monkeypatch):
    for name in ("DEEPSEEK", "OPENROUTER", "GEMINI"):
        monkeypatch.delenv(f"{name}_API_KEY", raising=False)
