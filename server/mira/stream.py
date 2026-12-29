"""Stream one structured answer from the model."""

import json
import logging
from collections.abc import AsyncIterator

from pydantic_core import from_json

from .extraction import InvalidDraft
from .usage import measured

LOG = logging.getLogger(__name__)
# Every answer starts with written reasoning. Higher levels of hidden reasoning took more than half
# of the time budget for one call without a better result.
LEVEL = "low"


class AgentError(Exception):
    pass


# Keep the schema for the model small. Pydantic enforces lengths and counts after streaming.
def inference_schema(value):
    if isinstance(value, list):
        return [inference_schema(v) for v in value]
    if isinstance(value, dict):
        result = {
            k: inference_schema(v)
            for k, v in value.items()
            if k not in {"minLength", "maxLength", "maxItems", "default", "settled"}
            # Drop the labels that Pydantic generates. A field named title is a dict and is kept.
            and not (k == "title" and isinstance(v, str))
        }
        # All fields are required, because their order guides the model's reasoning.
        if isinstance(result.get("properties"), dict):
            result["required"] = list(result["properties"])
        return result
    return value


async def converse(
    client,
    model: str,
    instructions: str,
    payload: dict,
    schema: dict,
    seconds: float,
) -> AsyncIterator[tuple[dict, str]]:
    """Stream one model call. Yields partial JSON on the way, then the complete text once."""
    with measured(model) as call:
        stream = await client.aio.interactions.create(
            model=model,
            input=json.dumps(payload, ensure_ascii=False),
            system_instruction=instructions,
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": schema,
            },
            generation_config={"max_output_tokens": 16_384, "thinking_level": LEVEL},
            store=False,
            stream=True,
            timeout=seconds,
        )
        raw = ""
        completed = False
        async with stream:
            async for event in stream:
                if event.event_type == "interaction.completed":
                    completed = event.interaction.status == "completed"
                    call.usage = getattr(event.interaction, "usage", None)
                    call.model = getattr(stream, "served_by", model)
                elif event.event_type in {"error", "interaction.failed"}:
                    # Only the code is logged, because the message could contain note text.
                    problem = getattr(event, "error", None)
                    LOG.warning(
                        "%s stopped mid-answer (%s)",
                        model,
                        getattr(problem, "code", None),
                    )
                    raise AgentError("interrupted")
                elif event.event_type == "step.delta" and event.delta.type == "text":
                    raw += event.delta.text
                    if len(raw) > 150_000:
                        raise InvalidDraft()
                    # Partial JSON only drives the progress display, never the result.
                    try:
                        partial = from_json(raw, allow_partial=True)
                    except ValueError:
                        continue
                    if isinstance(partial, dict):
                        yield partial, ""
    if not completed:
        LOG.warning("%s ended without completing its answer", model)
        raise AgentError("interrupted")
    if not raw:
        raise AgentError("blocked")
    yield {}, raw
