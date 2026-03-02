# intent_router.py
"""
Intent Router for Atlas

Purpose:
- Decide whether a user request needs deep reasoning (32B thinker)
- Or can be handled by a fast, lightweight responder

This file makes ZERO changes to safety, autonomy, or permissions.
It only routes intent.
"""

import re
from typing import Literal

FAST = "fast"
THINK = "think"


# ---- Heuristic keywords ----
THINK_KEYWORDS = [
    "design",
    "architecture",
    "reason",
    "analyze",
    "analysis",
    "optimize",
    "improve",
    "refactor",
    "why",
    "how does",
    "compare",
    "tradeoff",
    "explain deeply",
    "long term",
    "strategy",
    "multi step",
    "edge cases",
]

FAST_KEYWORDS = [
    "what is",
    "define",
    "list",
    "summarize",
    "short answer",
    "quick",
    "syntax",
    "example",
    "command",
    "error message",
]


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().strip())


def route_intent(user_input: str) -> Literal["fast", "think"]:
    """
    Decide which brain should answer.

    Rules:
    - Explicit deep reasoning → thinker
    - Short factual / utility → fast
    - Default → thinker (safety bias)
    """
    text = normalize(user_input)

    # Explicit override
    if text.startswith("think:"):
        return THINK
    if text.startswith("quick:"):
        return FAST

    # Keyword scoring
    think_score = sum(1 for k in THINK_KEYWORDS if k in text)
    fast_score = sum(1 for k in FAST_KEYWORDS if k in text)

    # Length heuristic
    if len(text.split()) > 40:
        think_score += 1

    if think_score > fast_score:
        return THINK

    if fast_score > think_score:
        return FAST

    # Safe default
    return THINK
