from decimal import Decimal

import pytest

from app.core import costs
from app.core.costs import Level, Usage


@pytest.mark.parametrize(
    ("spent", "level"),
    [
        ("4.99", Level.NORMAL),
        ("5.00", Level.DEFAULT_MODEL_ONLY),
        ("5.99", Level.DEFAULT_MODEL_ONLY),
        ("6.00", Level.BLOCKED),
    ],
)
def test_budget_levels(spent: str, level: Level) -> None:
    assert costs.level_for(Decimal(spent), Decimal(5)) is level


def test_cost_of_each_kind_of_token() -> None:
    usage = Usage(10_000, 1_000, 20_000, 40_000)

    assert costs.cost_usd("claude-sonnet-5-5", usage) == Decimal("0.084000")


def test_long_haiku_prompts_are_billed_at_the_higher_rate() -> None:
    assert costs.cost_usd("claude-haiku-5-5", Usage(100_000, 0, 0, 0)) == Decimal("0.01")
    assert costs.cost_usd("claude-haiku-5-5", Usage(100_002, 0, 0, 0)) == Decimal("0.050001")


def test_cost_of_a_real_haiku_call() -> None:
    assert costs.cost_usd("claude-haiku-5-5", Usage(49, 8, 0, 0)) == Decimal("0.000009")
