"""Tests for moving average indicators."""

from copy import deepcopy
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from ai_invest_assistant.domain import (
    Adjustment,
    DailyBar,
    DataSource,
    Market,
    SecurityId,
)
from ai_invest_assistant.indicators import ExponentialMovingAverage, Indicator, SimpleMovingAverage
from ai_invest_assistant.indicators.common import COMMON_MOVING_AVERAGE_WINDOWS

SECURITY_ID = SecurityId(Market.SHANGHAI, "600519")
OTHER_SECURITY_ID = SecurityId(Market.SHENZHEN, "000001")
OBSERVED_AT = datetime(2026, 8, 10, 10, 30, tzinfo=UTC)


def make_bar(
    *,
    index: int,
    close: Decimal,
    security_id: SecurityId = SECURITY_ID,
) -> DailyBar:
    trade_date = date(2026, 1, 1) + timedelta(days=index)
    return DailyBar(
        security_id=security_id,
        trade_date=trade_date,
        open=close,
        high=close,
        low=close,
        close=close,
        previous_close=None,
        volume=1000 + index,
        turnover=close * Decimal(1000 + index),
        adjustment=Adjustment.NONE,
        source=DataSource.AKSHARE,
        observed_at=OBSERVED_AT,
    )


def make_bars(closes: list[str], security_id: SecurityId = SECURITY_ID) -> tuple[DailyBar, ...]:
    return tuple(
        make_bar(index=index, close=Decimal(close), security_id=security_id)
        for index, close in enumerate(closes)
    )


def test_simple_moving_average_satisfies_indicator_protocol() -> None:
    indicator: Indicator = SimpleMovingAverage(5)

    result = indicator.calculate(make_bars(["1", "2", "3", "4", "5"]))

    assert result.name == "SMA"


def test_exponential_moving_average_satisfies_indicator_protocol() -> None:
    indicator: Indicator = ExponentialMovingAverage(5)

    result = indicator.calculate(make_bars(["1", "2", "3", "4", "5"]))

    assert result.name == "EMA"


@pytest.mark.parametrize("indicator", [SimpleMovingAverage(5), ExponentialMovingAverage(5)])
def test_indicators_reject_empty_input(indicator: Indicator) -> None:
    with pytest.raises(ValueError, match="empty"):
        indicator.calculate(())


@pytest.mark.parametrize("indicator", [SimpleMovingAverage(5), ExponentialMovingAverage(5)])
def test_indicators_reject_unsorted_bars(indicator: Indicator) -> None:
    bars = make_bars(["1", "2", "3", "4", "5"])
    unsorted_bars = (bars[0], bars[2], bars[1], bars[3], bars[4])

    with pytest.raises(ValueError, match="sorted"):
        indicator.calculate(unsorted_bars)


@pytest.mark.parametrize("indicator", [SimpleMovingAverage(5), ExponentialMovingAverage(5)])
def test_indicators_reject_duplicate_trade_dates(indicator: Indicator) -> None:
    bars = make_bars(["1", "2", "3", "4", "5"])
    duplicate = make_bar(index=1, close=Decimal("6"))
    duplicate_bars = (bars[0], bars[1], duplicate, bars[3], bars[4])

    with pytest.raises(ValueError, match="duplicate"):
        indicator.calculate(duplicate_bars)


@pytest.mark.parametrize("indicator", [SimpleMovingAverage(5), ExponentialMovingAverage(5)])
def test_indicators_reject_mixed_security_ids(indicator: Indicator) -> None:
    bars = make_bars(["1", "2", "3", "4", "5"])
    mixed_bars = (*bars[:4], make_bar(index=4, close=Decimal("5"), security_id=OTHER_SECURITY_ID))

    with pytest.raises(ValueError, match="security_id"):
        indicator.calculate(mixed_bars)


@pytest.mark.parametrize("window", COMMON_MOVING_AVERAGE_WINDOWS)
def test_simple_moving_average_accepts_common_preset_windows(window: int) -> None:
    assert SimpleMovingAverage(window).window == window


@pytest.mark.parametrize("window", COMMON_MOVING_AVERAGE_WINDOWS)
def test_exponential_moving_average_accepts_common_preset_windows(window: int) -> None:
    assert ExponentialMovingAverage(window).window == window


@pytest.mark.parametrize("indicator_type", [SimpleMovingAverage, ExponentialMovingAverage])
@pytest.mark.parametrize("window", [1, 9, 12, 26, 50])
def test_moving_averages_accept_arbitrary_positive_integer_windows(
    indicator_type: type[SimpleMovingAverage] | type[ExponentialMovingAverage],
    window: int,
) -> None:
    assert indicator_type(window).window == window


@pytest.mark.parametrize("indicator_type", [SimpleMovingAverage, ExponentialMovingAverage])
@pytest.mark.parametrize("window", [0, -1, -10])
def test_moving_averages_reject_non_positive_windows(
    indicator_type: type[SimpleMovingAverage] | type[ExponentialMovingAverage],
    window: int,
) -> None:
    with pytest.raises(ValueError, match="greater than 0"):
        indicator_type(window)


@pytest.mark.parametrize("indicator_type", [SimpleMovingAverage, ExponentialMovingAverage])
@pytest.mark.parametrize("window", [True, False, Decimal("5"), "5"])
def test_moving_averages_reject_non_integer_windows(
    indicator_type: type[SimpleMovingAverage] | type[ExponentialMovingAverage],
    window: object,
) -> None:
    with pytest.raises(ValueError, match="integer"):
        indicator_type(window)  # type: ignore[arg-type]


def test_simple_moving_average_returns_none_until_window_is_available() -> None:
    result = SimpleMovingAverage(5).calculate(make_bars(["1", "2", "3", "4"]))

    assert result.values == (None, None, None, None)


def test_exponential_moving_average_returns_none_until_window_is_available() -> None:
    result = ExponentialMovingAverage(5).calculate(make_bars(["1", "2", "3", "4"]))

    assert result.values == (None, None, None, None)


def test_simple_moving_average_calculates_window_values() -> None:
    result = SimpleMovingAverage(5).calculate(make_bars(["1", "2", "3", "4", "5", "6"]))

    assert result.values == (None, None, None, None, Decimal("3"), Decimal("4"))


def test_simple_moving_average_keeps_output_length_equal_to_input() -> None:
    bars = make_bars(["1", "2", "3", "4", "5", "6"])

    result = SimpleMovingAverage(5).calculate(bars)

    assert len(result.values) == len(bars)


def test_simple_moving_average_uses_decimal_without_float_tail() -> None:
    result = SimpleMovingAverage(5).calculate(make_bars(["0.1", "0.2", "0.3", "0.4", "0.5"]))

    assert result.values[-1] == Decimal("0.3")


def test_exponential_moving_average_uses_sma_for_first_available_value() -> None:
    result = ExponentialMovingAverage(5).calculate(make_bars(["1", "2", "3", "4", "5"]))

    assert result.values == (None, None, None, None, Decimal("3"))


def test_exponential_moving_average_calculates_standard_values() -> None:
    result = ExponentialMovingAverage(5).calculate(make_bars(["1", "2", "3", "4", "5", "6"]))

    assert result.values == (
        None,
        None,
        None,
        None,
        Decimal("3"),
        Decimal("4.000000000000000000000000000"),
    )


def test_exponential_moving_average_keeps_output_length_equal_to_input() -> None:
    bars = make_bars(["1", "2", "3", "4", "5", "6"])

    result = ExponentialMovingAverage(5).calculate(bars)

    assert len(result.values) == len(bars)


def test_exponential_moving_average_uses_decimal_without_float_tail() -> None:
    result = ExponentialMovingAverage(5).calculate(
        make_bars(["0.1", "0.2", "0.3", "0.4", "0.5", "0.6"])
    )

    assert result.values[-1] == Decimal("0.4")


@pytest.mark.parametrize("indicator", [SimpleMovingAverage(5), ExponentialMovingAverage(5)])
def test_indicators_preserve_security_id(indicator: Indicator) -> None:
    result = indicator.calculate(make_bars(["1", "2", "3", "4", "5"]))

    assert result.security_id == SECURITY_ID


@pytest.mark.parametrize("indicator", [SimpleMovingAverage(5), ExponentialMovingAverage(5)])
def test_indicators_include_parameters(indicator: Indicator) -> None:
    result = indicator.calculate(make_bars(["1", "2", "3", "4", "5"]))

    assert result.parameters == {"window": 5, "price": "close"}


@pytest.mark.parametrize("indicator", [SimpleMovingAverage(5), ExponentialMovingAverage(5)])
def test_indicators_do_not_modify_input(indicator: Indicator) -> None:
    bars = make_bars(["1", "2", "3", "4", "5", "6"])
    original = deepcopy(bars)

    indicator.calculate(bars)

    assert bars == original


def test_simple_moving_average_single_bar_has_single_none() -> None:
    result = SimpleMovingAverage(5).calculate(make_bars(["1"]))

    assert result.values == (None,)


def test_exponential_moving_average_single_bar_has_single_none() -> None:
    result = ExponentialMovingAverage(5).calculate(make_bars(["1"]))

    assert result.values == (None,)
