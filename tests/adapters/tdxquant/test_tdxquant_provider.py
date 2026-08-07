"""Tests for the TdxQuant market data provider."""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest

from ai_invest_assistant.adapters.tdxquant.errors import TdxQuantMappingError
from ai_invest_assistant.adapters.tdxquant.mapper import (
    FIELD_AMOUNT,
    FIELD_CLOSE,
    FIELD_HIGH,
    FIELD_LOW,
    FIELD_OPEN,
    FIELD_VOLUME,
)
from ai_invest_assistant.adapters.tdxquant.provider import TdxQuantMarketDataProvider
from ai_invest_assistant.domain import Adjustment, Currency, Market, Security, SecurityId

OBSERVED_AT = datetime(2026, 8, 7, 18, 30, tzinfo=UTC)
SECURITY_ID = SecurityId(Market.SHANGHAI, "600519")


class FakeSeries:
    def __init__(self, index: tuple[object, ...], values: tuple[object, ...]) -> None:
        self._index = index
        self._values = values

    def items(self) -> tuple[tuple[object, object], ...]:
        return tuple(zip(self._index, self._values, strict=True))


class FakeFrame:
    columns = ("600519.SH",)
    index = (date(2026, 8, 5),)

    def __init__(self, value: object) -> None:
        self._value = value

    def __getitem__(self, symbol: str) -> FakeSeries:
        assert symbol == "600519.SH"
        return FakeSeries(self.index, (self._value,))


class FakeClient:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def get_market_data(self, **kwargs: object) -> dict[str, FakeFrame]:
        self.calls.append(kwargs)
        return {
            FIELD_OPEN: FakeFrame("10.10"),
            FIELD_HIGH: FakeFrame("11.00"),
            FIELD_LOW: FakeFrame("9.90"),
            FIELD_CLOSE: FakeFrame("10.50"),
            FIELD_VOLUME: FakeFrame("1000"),
            FIELD_AMOUNT: FakeFrame("1.05"),
        }

    def get_market_snapshot(self, *, stock_code: str) -> dict[str, object]:
        assert stock_code == "600519.SH"
        return {
            "Now": "10.50",
            "LastClose": "10.00",
            "Volume": "1000",
            "Amount": "1.05",
        }


def test_provider_lists_injected_securities_sorted() -> None:
    first = Security(SecurityId(Market.SHENZHEN, "000001"), "Ping An", Currency.CNY)
    second = Security(SECURITY_ID, "Moutai", Currency.CNY)
    provider = TdxQuantMarketDataProvider(client=FakeClient(), securities=(second, first))

    assert [str(security.security_id) for security in provider.list_securities()] == [
        "000001.SZ",
        "600519.SH",
    ]


def test_get_daily_bars_calls_tdxquant_with_expected_parameters() -> None:
    client = FakeClient()
    provider = TdxQuantMarketDataProvider(
        client=client,
        now_provider=lambda: OBSERVED_AT,
        amount_multiplier=Decimal("10000"),
    )

    bars = provider.get_daily_bars(
        SECURITY_ID,
        date(2026, 8, 5),
        date(2026, 8, 6),
        Adjustment.FORWARD,
    )

    assert bars[0].turnover == Decimal("10500.00")
    assert client.calls == [
        {
            "stock_list": ["600519.SH"],
            "start_time": "20260805",
            "end_time": "20260806",
            "period": "1d",
            "count": -1,
            "dividend_type": "front",
            "field_list": [
                FIELD_OPEN,
                FIELD_HIGH,
                FIELD_LOW,
                FIELD_CLOSE,
                FIELD_VOLUME,
                FIELD_AMOUNT,
            ],
            "fill_data": True,
        }
    ]


def test_get_daily_bars_batch_uses_one_tdxquant_call() -> None:
    client = FakeClient()
    provider = TdxQuantMarketDataProvider(
        client=client,
        now_provider=lambda: OBSERVED_AT,
        amount_multiplier=Decimal("10000"),
    )

    bars_by_security = provider.get_daily_bars_batch(
        (SECURITY_ID,),
        date(2026, 8, 5),
        date(2026, 8, 6),
        Adjustment.NONE,
    )

    assert tuple(bars_by_security) == (SECURITY_ID,)
    assert bars_by_security[SECURITY_ID][0].close == Decimal("10.50")
    assert len(client.calls) == 1
    assert client.calls[0]["stock_list"] == ["600519.SH"]


def test_get_daily_bars_rejects_invalid_date_range() -> None:
    provider = TdxQuantMarketDataProvider(client=FakeClient())

    with pytest.raises(ValueError, match="start_date"):
        provider.get_daily_bars(SECURITY_ID, date(2026, 8, 6), date(2026, 8, 5))


def test_get_market_snapshot_maps_snapshot() -> None:
    provider = TdxQuantMarketDataProvider(
        client=FakeClient(),
        now_provider=lambda: OBSERVED_AT,
        amount_multiplier=Decimal("10000"),
    )

    snapshot = provider.get_market_snapshot(SECURITY_ID)

    assert snapshot.last_price == Decimal("10.50")
    assert snapshot.turnover == Decimal("10500.00")


def test_provider_rejects_naive_now_provider() -> None:
    provider = TdxQuantMarketDataProvider(
        client=FakeClient(),
        now_provider=lambda: datetime(2026, 8, 7, 18, 30),
    )

    with pytest.raises(TdxQuantMappingError, match="timezone-aware"):
        provider.get_daily_bars(SECURITY_ID, date(2026, 8, 5), date(2026, 8, 6))


def test_provider_rejects_non_mapping_market_data() -> None:
    class BadClient(FakeClient):
        def get_market_data(self, **kwargs: object) -> Any:
            return object()

    provider = TdxQuantMarketDataProvider(client=BadClient())

    with pytest.raises(TdxQuantMappingError, match="mapping"):
        provider.get_daily_bars(SECURITY_ID, date(2026, 8, 5), date(2026, 8, 6))
