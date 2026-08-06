"""Tests for trend screening rules."""

from decimal import Decimal

import pytest

from ai_invest_assistant.screening import CloseAboveSmaRule, ScreeningError, SmaAlignmentRule
from tests.screening.conftest import make_context, make_indicator


def test_close_above_sma_passes_when_latest_close_is_above_sma() -> None:
    context = make_context(indicators={"SMA5": make_indicator("SMA5", (Decimal("10"),))})

    result = CloseAboveSmaRule("SMA5").evaluate(context)

    assert result.passed is True
    assert result.score == Decimal("100")
    assert "above" in result.reason


def test_close_above_sma_fails_when_latest_close_is_not_above_sma() -> None:
    context = make_context(indicators={"SMA5": make_indicator("SMA5", (Decimal("12"),))})

    result = CloseAboveSmaRule("SMA5").evaluate(context)

    assert result.passed is False
    assert result.score == Decimal("0")


def test_close_above_sma_fails_when_latest_indicator_value_is_none() -> None:
    context = make_context(indicators={"SMA5": make_indicator("SMA5", (None,))})

    result = CloseAboveSmaRule("SMA5").evaluate(context)

    assert result.passed is False
    assert "None" in result.reason


def test_close_above_sma_raises_when_indicator_is_missing() -> None:
    with pytest.raises(ScreeningError, match="missing"):
        CloseAboveSmaRule("SMA5").evaluate(make_context())


def test_close_above_sma_rejects_blank_indicator_name() -> None:
    with pytest.raises(ScreeningError, match="blank"):
        CloseAboveSmaRule("")


def test_sma_alignment_passes_when_latest_values_are_strictly_descending() -> None:
    context = make_context(
        indicators={
            "SMA5": make_indicator("SMA5", (Decimal("12"),)),
            "SMA20": make_indicator("SMA20", (Decimal("11"),)),
            "SMA60": make_indicator("SMA60", (Decimal("10"),)),
        }
    )

    result = SmaAlignmentRule(("SMA5", "SMA20", "SMA60")).evaluate(context)

    assert result.passed is True
    assert result.score == Decimal("100")


def test_sma_alignment_fails_when_latest_values_are_not_aligned() -> None:
    context = make_context(
        indicators={
            "SMA5": make_indicator("SMA5", (Decimal("10"),)),
            "SMA20": make_indicator("SMA20", (Decimal("11"),)),
            "SMA60": make_indicator("SMA60", (Decimal("9"),)),
        }
    )

    result = SmaAlignmentRule(("SMA5", "SMA20", "SMA60")).evaluate(context)

    assert result.passed is False
    assert result.score == Decimal("0")


def test_sma_alignment_fails_when_any_latest_value_is_none() -> None:
    context = make_context(
        indicators={
            "SMA5": make_indicator("SMA5", (Decimal("12"),)),
            "SMA20": make_indicator("SMA20", (None,)),
            "SMA60": make_indicator("SMA60", (Decimal("10"),)),
        }
    )

    result = SmaAlignmentRule(("SMA5", "SMA20", "SMA60")).evaluate(context)

    assert result.passed is False
    assert "None" in result.reason


def test_sma_alignment_raises_when_indicator_is_missing() -> None:
    context = make_context(indicators={"SMA5": make_indicator("SMA5", (Decimal("12"),))})

    with pytest.raises(ScreeningError, match="missing"):
        SmaAlignmentRule(("SMA5", "SMA20")).evaluate(context)


@pytest.mark.parametrize("indicator_names", [(), ("SMA5",), ["SMA5", "SMA20"], ("SMA5", "")])
def test_sma_alignment_rejects_invalid_indicator_names(indicator_names: object) -> None:
    with pytest.raises(ScreeningError):
        SmaAlignmentRule(indicator_names)  # type: ignore[arg-type]


def test_sma_alignment_rejects_duplicate_indicator_names() -> None:
    with pytest.raises(ScreeningError, match="duplicate"):
        SmaAlignmentRule(("SMA5", "SMA5"))
