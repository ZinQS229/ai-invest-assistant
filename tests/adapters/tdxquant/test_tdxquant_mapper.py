"""Tests for TdxQuant row mapping."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from ai_invest_assistant.adapters.tdxquant.errors import TdxQuantMappingError
from ai_invest_assistant.adapters.tdxquant.mapper import (
    FIELD_AMOUNT,
    FIELD_CLOSE,
    FIELD_HIGH,
    FIELD_LOW,
    FIELD_OPEN,
    FIELD_VOLUME,
    adjustment_to_tdxquant,
    map_daily_bars,
    map_market_snapshot,
    security_id_to_tdx_symbol,
)
from ai_invest_assistant.domain import Adjustment, DataSource, Market, SecurityId

OBSERVED_AT = datetime(2026, 8, 7, 18, 30, tzinfo=UTC)
SECURITY_ID = SecurityId(Market.SHANGHAI, "600519")


class FakeSeries:
    def __init__(self, index: tuple[object, ...], values: tuple[object, ...]) -> None:
        self._index = index
        self._values = values

    def items(self) -> tuple[tuple[object, object], ...]:
        return tuple(zip(self._index, self._values, strict=True))


class ColumnFrame:
    def __init__(self, values: tuple[object, ...]) -> None:
        self.columns = ("600519.SH",)
        self.index = (date(2026, 8, 5), date(2026, 8, 6))
        self._values = values

    def __getitem__(self, symbol: str) -> FakeSeries:
        assert symbol == "600519.SH"
        return FakeSeries(self.index, self._values)


class RowFrame:
    def __init__(self, values: tuple[object, ...]) -> None:
        self.index = ("600519.SH",)
        self.columns = (date(2026, 8, 5), date(2026, 8, 6))
        self.loc = RowLocator(self._series(values))

    def _series(self, values: tuple[object, ...]) -> FakeSeries:
        return FakeSeries(self.columns, values)


class RowLocator:
    def __init__(self, series: FakeSeries) -> None:
        self._series = series

    def __getitem__(self, symbol: str) -> FakeSeries:
        assert symbol == "600519.SH"
        return self._series


def raw_data(frame_type: type[ColumnFrame] | type[RowFrame] = ColumnFrame) -> dict[str, object]:
    return {
        FIELD_OPEN: frame_type(("10.10", "10.20")),
        FIELD_HIGH: frame_type(("11.00", "11.10")),
        FIELD_LOW: frame_type(("9.90", "10.00")),
        FIELD_CLOSE: frame_type(("10.50", "10.80")),
        FIELD_VOLUME: frame_type(("1000", "1200")),
        FIELD_AMOUNT: frame_type(("1.05", "1.30")),
    }


def test_adjustment_to_tdxquant_maps_domain_enum() -> None:
    assert adjustment_to_tdxquant(Adjustment.NONE) == "none"
    assert adjustment_to_tdxquant(Adjustment.FORWARD) == "front"
    assert adjustment_to_tdxquant(Adjustment.BACKWARD) == "back"


def test_security_id_to_tdx_symbol() -> None:
    assert security_id_to_tdx_symbol(SECURITY_ID) == "600519.SH"


def test_map_daily_bars_maps_column_oriented_data() -> None:
    bars = map_daily_bars(
        raw_data(),
        security_id=SECURITY_ID,
        adjustment=Adjustment.NONE,
        observed_at=OBSERVED_AT,
        amount_multiplier=Decimal("10000"),
    )

    assert [bar.trade_date for bar in bars] == [date(2026, 8, 5), date(2026, 8, 6)]
    assert bars[0].close == Decimal("10.50")
    assert bars[0].turnover == Decimal("10500.00")
    assert bars[1].previous_close == Decimal("10.50")
    assert bars[0].source == DataSource.TDXQUANT


def test_map_daily_bars_maps_row_oriented_data() -> None:
    bars = map_daily_bars(
        raw_data(RowFrame),
        security_id=SECURITY_ID,
        adjustment=Adjustment.NONE,
        observed_at=OBSERVED_AT,
        amount_multiplier=Decimal("1"),
    )

    assert bars[0].turnover == Decimal("1.05")


def test_map_daily_bars_rejects_missing_required_field() -> None:
    data = raw_data()
    del data[FIELD_OPEN]

    with pytest.raises(TdxQuantMappingError, match="missing required"):
        map_daily_bars(
            data,
            security_id=SECURITY_ID,
            adjustment=Adjustment.NONE,
            observed_at=OBSERVED_AT,
            amount_multiplier=Decimal("1"),
        )


def test_map_daily_bars_rejects_unknown_symbol() -> None:
    with pytest.raises(TdxQuantMappingError, match="does not contain symbol"):
        map_daily_bars(
            raw_data(),
            security_id=SecurityId(Market.SHENZHEN, "000001"),
            adjustment=Adjustment.NONE,
            observed_at=OBSERVED_AT,
            amount_multiplier=Decimal("1"),
        )


def test_map_market_snapshot_maps_valid_snapshot() -> None:
    snapshot = map_market_snapshot(
        {
            "Now": "10.50",
            "LastClose": "10.00",
            "Volume": "1000",
            "Amount": "1.05",
        },
        security_id=SECURITY_ID,
        observed_at=OBSERVED_AT,
        amount_multiplier=Decimal("10000"),
    )

    assert snapshot.security_id == SECURITY_ID
    assert snapshot.last_price == Decimal("10.50")
    assert snapshot.change_percent == Decimal("5.00")
    assert snapshot.turnover == Decimal("10500.00")
