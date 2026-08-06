"""Tests for price screening rules."""

from decimal import Decimal

import pytest

from ai_invest_assistant.screening import DistanceFromRecentHighRule, ScreeningError
from tests.screening.conftest import make_bars, make_context


def test_distance_from_recent_high_passes_when_distance_is_within_threshold() -> None:
    context = make_context(bars=make_bars(["10", "12", "11"]))

    result = DistanceFromRecentHighRule(3, Decimal("10")).evaluate(context)

    assert result.passed is True
    assert result.score == Decimal("100")
    assert "8.333333333333333333333333333%" in result.reason


def test_distance_from_recent_high_fails_when_distance_exceeds_threshold() -> None:
    context = make_context(bars=make_bars(["10", "12", "10"]))

    result = DistanceFromRecentHighRule(3, Decimal("10")).evaluate(context)

    assert result.passed is False
    assert result.score == Decimal("0")


def test_distance_from_recent_high_uses_only_lookback_window() -> None:
    context = make_context(bars=make_bars(["100", "10", "12", "11"]))

    result = DistanceFromRecentHighRule(3, Decimal("10")).evaluate(context)

    assert result.passed is True


def test_distance_from_recent_high_uses_decimal_without_float_tail() -> None:
    context = make_context(bars=make_bars(["0.1", "0.2", "0.19"]))

    result = DistanceFromRecentHighRule(3, Decimal("5")).evaluate(context)

    assert result.passed is True
    assert "5.00%" in result.reason


@pytest.mark.parametrize("lookback_days", [0, -1, True, Decimal("3")])
def test_distance_from_recent_high_rejects_invalid_lookback(lookback_days: object) -> None:
    with pytest.raises(ScreeningError):
        DistanceFromRecentHighRule(lookback_days, Decimal("10"))  # type: ignore[arg-type]


@pytest.mark.parametrize("threshold", [Decimal("-1"), Decimal("NaN"), 10])
def test_distance_from_recent_high_rejects_invalid_threshold(threshold: object) -> None:
    with pytest.raises(ScreeningError):
        DistanceFromRecentHighRule(3, threshold)  # type: ignore[arg-type]
