"""Small English commitment classifier. Raw names and note contents are never training data."""

import math
import re

VERBS = (
    r"review|check|send|share|prepare|publish|create|confirm|assign|draft|write|call|"
    r"finish|book|meet|contact|schedule|email|organise|organize|fix|order|test|invite|"
    r"pin|add|collect|fill|complete|choose|update|design|post|find|reach|follow up|"
    r"discuss|build|submit|file|deliver|lead|run|upload|arrange|present|plan|verify|"
    r"finalise|finalize|pay|remind|sign|make|document|outline|revise|send out|report|bump|sort out|rotate|trace|spin up|set up"
)
FIRST = r"\b(?:i(?:['’]ll| will| shall| need to| have to| must| agree to|(?:['’]m| am) (?:going to|gonna|taking|sending|doing))|let me)\b"
GROUP = r"\b(?:we (?:need to|must|have to|will|agreed to)|we['’]ll|everyone (?:must|needs to|has to)|each (?:of us|person)|everybody has to)\b"
HEDGE = r"\b(?:possibly|maybe|might|could be|tentative|perhaps|assuming|hypothetically|if we|for example|let['’]s say|suppose)\b"
NEGATED = r"\b(?:cancel\w*|never|already|no longer|don['’]t|won['’]t|do not|didn['’]t|cannot|can['’]t|completed|finished|instead of|not needed)\b"
PATTERNS = {
    "first": FIRST,
    "group": GROUP,
    "named": r"\b\w+ (?:will|shall|needs to|has to|promised to|agreed to|is going to|must|is responsible for)\b",
    "scheduled": r"\b(?:is|am|are|['’]m) (?:sending|bringing|sharing|booking|writing|drafting|updating|designing|preparing|doing)\b",
    "request": r"\b(?:please|can you|could you|would you|remind me to|assigned to)\b",
    "imperative": rf"^(?:also,? |please )?(?:{VERBS})\b",
    "action": rf"\b(?:{VERBS})\b",
    "time": r"\b(?:today|tonight|tomorrow|before|by|next week|\w+day)\b",
    "label": r"^(?:[-*•]|todo:|task:|action:)",
    "tentative": HEDGE,
    "closed": NEGATED,
    "meeting": r"\b(?:my screen|hear me|see me|mute|joining the call|hello|try to share|wait for|leave now|give me a moment|lunch|back to work)\b",
    "question": r"^(?:do|does|what|why|when|how|where|who|is|did|will|have)\b",
    "story": r"\b(?:asked about|said that|wonder|idea|used to|discussed|yesterday|in the past|last week|want to ask)\b",
}
RULES = {k: re.compile(v, re.IGNORECASE) for k, v in PATTERNS.items()}


def features(text: str) -> set[str]:
    return {"bias"} | {k for k, pattern in RULES.items() if pattern.search(text)}


def predict(active: set[str], weights: dict[str, float]) -> float:
    logit = sum(weights.get(k, 0.0) for k in sorted(active))
    return 1.0 / (1.0 + math.exp(-logit))


def commitment(text: str) -> float:
    from .intent_weights import WEIGHTS

    return predict(features(text), WEIGHTS)
