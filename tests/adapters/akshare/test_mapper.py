"""Tests for AKShare row mapping."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from ai_invest_assistant.adapters.akshare.errors import MarketDataMappingError
from ai_invest_assistant.adapters.akshare.mapper import (
    adjustment_to_akshare,
    map_daily_bar_row,
    map_market_snapshot_row,
    map_security_row,
    market_from_code,
)
from ai_invest_assistant.domain import Adjustment, Currency, DataSource, Market, SecurityId

OBSERVED_AT = datetime(2026, 8, 6, 10, 30, tzinfo=UTC)
SECURITY_ID = SecurityId(Market.SHANGHAI, "600519")


@pytest.mark.parametrize(
    "code, market",
    [
        ("600519", Market.SHANGHAI),
        ("000001", Market.SHENZHEN),
        ("300750", Market.SHENZHEN),
        ("430047", Market.BEIJING),
        ("830799", Market.BEIJING),
    ],
)
def test_market_from_code_maps_common_a_share_prefixes(code: str, market: Market) -> None:
    assert market_from_code(code) == market


def test_market_from_code_rejects_unknown_six_digit_code() -> None:
    with pytest.raises(MarketDataMappingError, match="cannot identify"):
        market_from_code("200001")


def test_adjustment_to_akshare_maps_domain_enum() -> None:
    assert adjustment_to_akshare(Adjustment.NONE) == ""
    assert adjustment_to_akshare(Adjustment.FORWARD) == "qfq"
    assert adjustment_to_akshare(Adjustment.BACKWARD) == "hfq"


def test_map_security_row_maps_valid_row() -> None:
    security = map_security_row({"代码": "600519", "名称": "贵州茅台"})

    assert security.security_id == SECURITY_ID
    assert security.name == "贵州茅台"
    assert security.currency == Currency.CNY


def test_map_daily_bar_row_maps_valid_row() -> None:
    bar = map_daily_bar_row(
        {
            "日期": "2026-08-05",
            "开盘": "10.10",
            "最高": "11.00",
            "最低": "9.90",
            "收盘": "10.50",
            "昨收": "10.00",
            "成交量": "1000",
            "成交额": "10500.50",
        },
        security_id=SECURITY_ID,
        adjustment=Adjustment.NONE,
        observed_at=OBSERVED_AT,
    )

    assert bar.trade_date == date(2026, 8, 5)
    assert bar.open == Decimal("10.10")
    assert bar.previous_close == Decimal("10.00")
    assert bar.volume == 1000
    assert bar.source == DataSource.AKSHARE


def test_map_market_snapshot_row_maps_valid_row() -> None:
    snapshot = map_market_snapshot_row(
        {
            "代码": "600519",
            "最新价": "10.50",
            "涨跌幅": "1.25",
            "成交量": "1000",
            "成交额": "10500.50",
        },
        observed_at=OBSERVED_AT,
    )

    assert snapshot.security_id == SECURITY_ID
    assert snapshot.last_price == Decimal("10.50")
    assert snapshot.change_percent == Decimal("1.25")


def test_missing_required_field_raises_mapping_error() -> None:
    with pytest.raises(MarketDataMappingError, match="missing required"):
        map_security_row({"名称": "贵州茅台"})


@pytest.mark.parametrize("value", [None, "", "--", float("nan")])
def test_missing_like_values_raise_mapping_error(value: object) -> None:
    with pytest.raises(MarketDataMappingError):
        map_market_snapshot_row(
            {
                "代码": "600519",
                "最新价": value,
                "涨跌幅": "1.25",
                "成交量": "1000",
                "成交额": "10500.50",
            },
            observed_at=OBSERVED_AT,
        )


def test_optional_missing_change_percent_maps_to_none() -> None:
    snapshot = map_market_snapshot_row(
        {
            "代码": "600519",
            "最新价": "10.50",
            "涨跌幅": "--",
            "成交量": "1000",
            "成交额": "10500.50",
        },
        observed_at=OBSERVED_AT,
    )

    assert snapshot.change_percent is None


def test_float_to_decimal_uses_string_conversion() -> None:
    snapshot = map_market_snapshot_row(
        {
            "代码": "600519",
            "最新价": 0.1,
            "涨跌幅": "1.25",
            "成交量": "1000",
            "成交额": "10500.50",
        },
        observed_at=OBSERVED_AT,
    )

    assert snapshot.last_price == Decimal("0.1")
