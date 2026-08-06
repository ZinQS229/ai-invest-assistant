"""Tests for daily and point-in-time market data."""

from dataclasses import FrozenInstanceError
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from ai_invest_assistant.domain import (
    Adjustment,
    DailyBar,
    DataSource,
    DomainError,
    Market,
    MarketSnapshot,
    SecurityId,
)

SECURITY_ID = SecurityId(Market.SHANGHAI, "600519")
OBSERVED_AT = datetime(2026, 8, 6, 10, 30, tzinfo=UTC)


def make_daily_bar(**changes: object) -> DailyBar:
    values: dict[str, object] = {
        "security_id": SECURITY_ID,
        "trade_date": date(2026, 8, 5),
        "open": Decimal("10.00"),
        "high": Decimal("12.00"),
        "low": Decimal("9.50"),
        "close": Decimal("11.00"),
        "previous_close": Decimal("10.00"),
        "volume": 1000,
        "turnover": Decimal("10500.00"),
        "adjustment": Adjustment.NONE,
        "source": DataSource.AKSHARE,
        "observed_at": OBSERVED_AT,
    }
    values.update(changes)
    return DailyBar(**values)  # type: ignore[arg-type]


def test_daily_bar_accepts_valid_values_and_calculates_change() -> None:
    bar = make_daily_bar()

    assert bar.change == Decimal("1.00")
    assert bar.change_percent == Decimal("10.0")


def test_daily_bar_without_previous_close_has_no_change() -> None:
    bar = make_daily_bar(previous_close=None)

    assert bar.change is None
    assert bar.change_percent is None


@pytest.mark.parametrize(
    "changes",
    [
        {"high": Decimal("9.99")},
        {"low": Decimal("10.01")},
        {"open": Decimal("0")},
        {"close": Decimal("-1")},
        {"previous_close": Decimal("0")},
    ],
)
def test_daily_bar_rejects_invalid_price_relationships(changes: dict[str, object]) -> None:
    with pytest.raises(DomainError):
        make_daily_bar(**changes)


@pytest.mark.parametrize("invalid", [Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity")])
@pytest.mark.parametrize("field_name", ["open", "high", "low", "close", "turnover"])
def test_daily_bar_rejects_non_finite_decimals(field_name: str, invalid: Decimal) -> None:
    with pytest.raises(DomainError, match="finite"):
        make_daily_bar(**{field_name: invalid})


@pytest.mark.parametrize("changes", [{"volume": -1}, {"turnover": Decimal("-0.01")}])
def test_daily_bar_rejects_negative_activity(changes: dict[str, object]) -> None:
    with pytest.raises(DomainError):
        make_daily_bar(**changes)


def test_daily_bar_rejects_naive_observation_time() -> None:
    with pytest.raises(DomainError, match="timezone-aware"):
        make_daily_bar(observed_at=datetime(2026, 8, 6, 10, 30))


def test_daily_bar_accepts_observation_on_trade_date() -> None:
    observed_at = datetime(2026, 8, 5, 23, 59, tzinfo=UTC)

    assert make_daily_bar(observed_at=observed_at).observed_at == observed_at


def test_daily_bar_rejects_observation_before_trade_date() -> None:
    with pytest.raises(DomainError, match="earlier than trade_date"):
        make_daily_bar(observed_at=datetime(2026, 8, 4, 23, 59, tzinfo=UTC))


def test_daily_bar_is_immutable() -> None:
    bar = make_daily_bar()

    with pytest.raises(FrozenInstanceError):
        bar.close = Decimal("12")  # type: ignore[misc]


def test_market_snapshot_accepts_valid_values() -> None:
    snapshot = MarketSnapshot(
        security_id=SECURITY_ID,
        last_price=Decimal("11.00"),
        change_percent=Decimal("10.0"),
        volume=1000,
        turnover=Decimal("10500.00"),
        source=DataSource.AKSHARE,
        observed_at=OBSERVED_AT,
    )

    assert snapshot.last_price == Decimal("11.00")


@pytest.mark.parametrize(
    "field_name, invalid",
    [
        ("last_price", Decimal("NaN")),
        ("last_price", Decimal("0")),
        ("change_percent", Decimal("Infinity")),
        ("turnover", Decimal("-1")),
        ("volume", -1),
    ],
)
def test_market_snapshot_rejects_invalid_values(field_name: str, invalid: object) -> None:
    values: dict[str, object] = {
        "security_id": SECURITY_ID,
        "last_price": Decimal("11.00"),
        "change_percent": Decimal("10.0"),
        "volume": 1000,
        "turnover": Decimal("10500.00"),
        "source": DataSource.AKSHARE,
        "observed_at": OBSERVED_AT,
    }
    values[field_name] = invalid

    with pytest.raises(DomainError):
        MarketSnapshot(**values)  # type: ignore[arg-type]
