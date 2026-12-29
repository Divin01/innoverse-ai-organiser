"""Log token usage per model call and per request. Note content is never logged."""

import logging
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from time import monotonic

LOG = logging.getLogger("mira.usage")
FIELDS = {
    "input": "total_input_tokens",
    "cached": "total_cached_tokens",
    "output": "total_output_tokens",
    "thinking": "total_thought_tokens",
}
# Totals since the process started.
totals = {"requests": 0, "calls": 0, **dict.fromkeys(FIELDS, 0)}


@dataclass
class Call:
    model: str
    usage: object | None = None
    problem: str = ""
    started: float = field(default_factory=monotonic)


current: ContextVar[list[dict] | None] = ContextVar("mira_usage", default=None)


def tokens(usage) -> dict[str, int]:
    return {name: getattr(usage, key, None) or 0 for name, key in FIELDS.items()}


def written(count: dict[str, int]) -> str:
    """Format token counts for the log. Cached tokens are part of the input."""
    return (
        f"{count['input']:,} in ({count['cached']:,} cached), "
        f"{count['output']:,} out, {count['thinking']:,} thinking"
    )


@contextmanager
def measured(model: str):
    """Log one model call. The caller sets `usage` when the provider reports it."""
    call = Call(model)
    try:
        yield call
    except BaseException as exc:
        call.problem = type(exc).__name__
        raise
    finally:
        count = tokens(call.usage)
        calls = current.get()
        if calls is not None:
            calls.append(count)
        LOG.info(
            "%s: %s, %.1fs%s",
            call.model,
            written(count) if call.usage else "no tokens reported",
            monotonic() - call.started,
            f" ({call.problem})" if call.problem else "",
        )


@contextmanager
def request(name: str):
    """Log the total of all model calls within one request."""
    calls: list[dict] = []
    # Each request runs in its own task, so the context needs no reset.
    current.set(calls)
    try:
        yield calls
    finally:
        if calls:
            total = {key: sum(c[key] for c in calls) for key in FIELDS}
            for key, value in {"requests": 1, "calls": len(calls), **total}.items():
                totals[key] += value
            LOG.info(
                "%s total: %d %s, %s | since start (%d): %s",
                name,
                len(calls),
                "call" if len(calls) == 1 else "calls",
                written(total),
                totals["requests"],
                written(totals),
            )


def show() -> None:
    """Print the usage lines next to the server log."""
    LOG.setLevel(logging.INFO)
    if not LOG.handlers and not logging.getLogger().handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("TOKENS:   %(message)s"))
        LOG.addHandler(handler)
