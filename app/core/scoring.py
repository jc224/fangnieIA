"""Rule-based prospect score (MVP), with the weights of the validated simulation."""

import math
from dataclasses import dataclass
from typing import Literal

Temperature = Literal["hot", "warm", "cold"]
FactorKey = Literal["interactions", "budget", "timeline", "source"]

BASE = -2.2
INTERACTION_WEIGHT = 0.35
BUDGET_WEIGHT = 1.1
SHORT_TIMELINE_WEIGHT = 0.9
# Writing in private shows more interest than a public comment.
SOURCE_WEIGHTS = {"facebook": 0.2, "messenger": 0.3, "whatsapp": 0.4}
HOT_SCORE = 75
WARM_SCORE = 40


@dataclass(frozen=True)
class Score:
    value: int
    temperature: Temperature
    factors: dict[FactorKey, float]


def score_lead(
    source: str, interactions: int, budget_gnf: int | None, timeline: str | None
) -> Score:
    factors: dict[FactorKey, float] = {
        "interactions": round(INTERACTION_WEIGHT * interactions, 2),
        "budget": BUDGET_WEIGHT if budget_gnf is not None else 0,
        "timeline": SHORT_TIMELINE_WEIGHT if timeline == "now" else 0,
        "source": SOURCE_WEIGHTS[source],
    }
    value = round(100 / (1 + math.exp(-(BASE + sum(factors.values())))))
    temperature: Temperature = "cold"
    if value >= HOT_SCORE:
        temperature = "hot"
    elif value >= WARM_SCORE:
        temperature = "warm"
    return Score(value, temperature, factors)
