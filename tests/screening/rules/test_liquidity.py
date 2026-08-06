"""Tests for liquidity screening rules."""

from decimal import Decimal

import pytest

from ai_invest_assistant.screening import MinimumTurnoverRule, ScreeningError
from tests.screening.conftest import make_bar, make_context


def test_minimum_turnover_rule_passes_when_latest_turnover_reaches_threshold() -> None:
    context = make_context(bars=(make_bar(index=0, close=Decimal("10"), turnover=Decimal("1000")),))

    result = MinimumTurnoverRule(Decimal("1000")).evaluate(context)

    assert result.passed is True
    assert result.score == Decimal("100")
    assert "at least" in result.reason


def test_minimum_turnover_rule_fails_when_latest_turnover_is_below_threshold() -> None:
    context = make_context(bars=(make_bar(index=0, close=Decimal("10"), turnover=Decimal("999")),))

    result = MinimumTurnoverRule(Decimal("1000")).evaluate(context)

    assert result.passed is False
    assert result.score == Decimal("0")
    assert "below" in result.reason


@pytest.mark.parametrize("threshold", [Decimal("-1"), Decimal("NaN"), 1000])
def test_minimum_turnover_rule_rejects_invalid_threshold(threshold: object) -> None:
    with pytest.raises(ScreeningError):
        MinimumTurnoverRule(threshold)  # type: ignore[arg-type]
