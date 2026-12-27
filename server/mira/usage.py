"""Count the tokens behind every request. Only numbers are logged, never a word of a note."""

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
# Since this process started.
totals = {"requests": 0, "calls": 0, "cost": 0.0, **dict.fromkeys(FIELDS, 0)}


@dataclass
class Call:
    model: str
    usage: object | None = None
    problem: str = ""
    started: float = field(default_factory=monotonic)


current: ContextVar[list[dict] | None] = ContextVar("mira_usage", default=None)


def tokens(usage) -> dict[str, int]:
    return {name: getattr(usage, key, None) or 0 for name, key in FIELDS.items()}


def price(usage) -> float:
    """What the provider says it charged. Google does not say."""
    return getattr(usage, "cost", None) or 0.0


def written(count: dict[str, int]) -> str:
    """Cached tokens are part of the input and cost a fraction of the rest."""
    return (
        f"{count['input']:,} in ({count['cached']:,} cached), "
        f"{count['output']:,} out, {count['thinking']:,} thinking"
        + (f", ${count['cost']:.4f}" if count["cost"] else "")
    )


@contextmanager
def measured(model: str):
    """Wrap one model call. Set usage on the result once the provider reports it."""
    call = Call(model)
    try:
        yield call
    except BaseException as exc:
        call.problem = type(exc).__name__
        raise
    finally:
        count = {**tokens(call.usage), "cost": price(call.usage)}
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
    """Add up every call that one request from the browser needed."""
    calls: list[dict] = []
    # Each request runs in its own task, so nothing has to be put back afterwards.
    current.set(calls)
    try:
        yield calls
    finally:
        if calls:
            total = {key: sum(c[key] for c in calls) for key in (*FIELDS, "cost")}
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
    """Make the lines visible next to the server's own log."""
    LOG.setLevel(logging.INFO)
    if not LOG.handlers and not logging.getLogger().handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("TOKENS:   %(message)s"))
        LOG.addHandler(handler)
