"""Tests for the AKShare market data provider."""

from copy import deepcopy
from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from ai_invest_assistant.adapters.akshare.client import AkshareClient
from ai_invest_assistant.adapters.akshare.errors import (
    MarketDataMappingError,
    MarketDataUnavailableError,
)
from ai_invest_assistant.adapters.akshare.mapper import (
    FIELD_CHANGE_PERCENT,
    FIELD_CLOSE,
    FIELD_CODE,
    FIELD_DATE,
    FIELD_HIGH,
    FIELD_LATEST_PRICE,
    FIELD_LOW,
    FIELD_NAME,
    FIELD_OPEN,
    FIELD_PREVIOUS_CLOSE,
    FIELD_TURNOVER,
    FIELD_VOLUME,
)
from ai_invest_assistant.adapters.akshare.provider import AkshareMarketDataProvider
from ai_invest_assistant.domain import Adjustment, Market, SecurityId

OBSERVED_AT = datetime(2026, 8, 6, 10, 30, tzinfo=UTC)
SECURITY_ID = SecurityId(Market.SHANGHAI, "600519")


class FakeFrame:
    """Minimal DataFrame-like object used to keep tests offline."""

    def __init__(self, records: list[dict[str, object]]) -> None:
        self.records = records

    def to_dict(self, orient: str) -> list[dict[str, object]]:
        assert orient == "records"
        return self.records

    def rename(self, *, columns: dict[str, str]) -> "FakeFrame":
        return FakeFrame(
            [
                {columns.get(key, key): value for key, value in record.items()}
                for record in self.records
            ]
        )


class FakeClient:
    def __init__(
        self,
        *,
        spot_records: list[dict[str, object]] | None = None,
        daily_records: list[dict[str, object]] | None = None,
    ) -> None:
        self.spot_frame = FakeFrame(spot_records if spot_records is not None else [])
        self.daily_frame = FakeFrame(daily_records if daily_records is not None else [])
        self.daily_calls: list[dict[str, str]] = []

    def stock_a_spot(self) -> FakeFrame:
        return self.spot_frame

    def stock_a_daily(
        self,
        *,
        symbol: str,
        start_date: str,
        end_date: str,
        adjustment: str,
    ) -> FakeFrame:
        self.daily_calls.append(
            {
                "symbol": symbol,
                "start_date": start_date,
                "end_date": end_date,
                "adjustment": adjustment,
            }
        )
        return self.daily_frame


def make_provider(client: FakeClient) -> AkshareMarketDataProvider:
    return AkshareMarketDataProvider(client=client, now_provider=lambda: OBSERVED_AT)


def daily_row(trade_date: str) -> dict[str, object]:
    return {
        FIELD_DATE: trade_date,
        FIELD_OPEN: "10.10",
        FIELD_HIGH: "11.00",
        FIELD_LOW: "9.90",
        FIELD_CLOSE: "10.50",
        FIELD_PREVIOUS_CLOSE: "10.00",
        FIELD_VOLUME: "1000",
        FIELD_TURNOVER: "10500.50",
    }


def snapshot_row(code: str = "600519") -> dict[str, object]:
    return {
        FIELD_CODE: code,
        FIELD_NAME: "Kweichow Moutai",
        FIELD_LATEST_PRICE: "10.50",
        FIELD_CHANGE_PERCENT: "1.25",
        FIELD_VOLUME: "1000",
        FIELD_TURNOVER: "10500.50",
    }


def test_client_converts_upstream_exception_to_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    def raise_upstream() -> None:
        raise RuntimeError("upstream changed")

    monkeypatch.setitem(
        __import__("sys").modules,
        "akshare",
        SimpleNamespace(
            stock_zh_a_spot_em=raise_upstream,
            stock_info_a_code_name=raise_upstream,
        ),
    )

    with pytest.raises(MarketDataUnavailableError) as exc_info:
        AkshareClient().stock_a_spot()

    assert isinstance(exc_info.value.__cause__, RuntimeError)


def test_client_falls_back_to_code_name_security_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_upstream() -> None:
        raise RuntimeError("eastmoney unavailable")

    monkeypatch.setitem(
        __import__("sys").modules,
        "akshare",
        SimpleNamespace(
            stock_zh_a_spot_em=raise_upstream,
            stock_info_a_code_name=lambda: FakeFrame(
                [{"code": "600519", "name": "Kweichow Moutai"}]
            ),
        ),
    )

    records = AkshareClient().stock_a_spot().to_dict("records")

    assert records == [{FIELD_CODE: "600519", FIELD_NAME: "Kweichow Moutai"}]


def test_client_falls_back_to_tx_daily_data(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, str]] = []

    def raise_upstream(**_: object) -> None:
        raise RuntimeError("eastmoney unavailable")

    def stock_zh_a_hist_tx(**kwargs: str) -> FakeFrame:
        calls.append(kwargs)
        return FakeFrame(
            [
                {
                    "date": "2026-08-05",
                    "open": "10.10",
                    "high": "11.00",
                    "low": "9.90",
                    "close": "10.50",
                    "volume": "1000",
                    "amount": "10500.50",
                }
            ]
        )

    monkeypatch.setitem(
        __import__("sys").modules,
        "akshare",
        SimpleNamespace(
            stock_zh_a_hist=raise_upstream,
            stock_zh_a_hist_tx=stock_zh_a_hist_tx,
        ),
    )

    records = (
        AkshareClient()
        .stock_a_daily(
            symbol="600519",
            start_date="20260805",
            end_date="20260806",
            adjustment="",
        )
        .to_dict("records")
    )

    assert calls == [
        {
            "symbol": "sh600519",
            "start_date": "20260805",
            "end_date": "20260806",
            "adjust": "",
        }
    ]
    assert records[0][FIELD_DATE] == "2026-08-05"
    assert records[0][FIELD_TURNOVER] == "10500.50"


def test_list_securities_maps_and_sorts_strictly() -> None:
    provider = make_provider(
        FakeClient(
            spot_records=[
                {FIELD_CODE: "000001", FIELD_NAME: "Ping An Bank"},
                {FIELD_CODE: "600519", FIELD_NAME: "Kweichow Moutai"},
            ]
        )
    )

    securities = provider.list_securities()

    assert [str(security.security_id) for security in securities] == ["000001.SZ", "600519.SH"]


def test_list_securities_rejects_invalid_row() -> None:
    provider = make_provider(FakeClient(spot_records=[{FIELD_CODE: "200001", FIELD_NAME: "Bad"}]))

    with pytest.raises(MarketDataMappingError):
        provider.list_securities()


def test_get_daily_bars_rejects_invalid_date_range() -> None:
    provider = make_provider(FakeClient())

    with pytest.raises(ValueError, match="start_date"):
        provider.get_daily_bars(SECURITY_ID, date(2026, 8, 6), date(2026, 8, 5))


def test_get_daily_bars_returns_empty_tuple_for_empty_result() -> None:
    provider = make_provider(FakeClient(daily_records=[]))

    assert provider.get_daily_bars(SECURITY_ID, date(2026, 8, 5), date(2026, 8, 6)) == ()


def test_get_daily_bars_sorts_by_trade_date_and_maps_adjustment() -> None:
    client = FakeClient(daily_records=[daily_row("2026-08-06"), daily_row("2026-08-05")])
    provider = make_provider(client)

    bars = provider.get_daily_bars(
        SECURITY_ID,
        date(2026, 8, 5),
        date(2026, 8, 6),
        Adjustment.FORWARD,
    )

    assert [bar.trade_date for bar in bars] == [date(2026, 8, 5), date(2026, 8, 6)]
    assert client.daily_calls == [
        {
            "symbol": "600519",
            "start_date": "20260805",
            "end_date": "20260806",
            "adjustment": "qfq",
        }
    ]


def test_get_daily_bars_rejects_duplicate_trade_date() -> None:
    provider = make_provider(
        FakeClient(daily_records=[daily_row("2026-08-05"), daily_row("2026-08-05")])
    )

    with pytest.raises(MarketDataMappingError, match="duplicate"):
        provider.get_daily_bars(SECURITY_ID, date(2026, 8, 5), date(2026, 8, 6))


def test_get_market_snapshot_finds_exact_code() -> None:
    provider = make_provider(
        FakeClient(spot_records=[snapshot_row("000001"), snapshot_row("600519")])
    )

    snapshot = provider.get_market_snapshot(SECURITY_ID)

    assert snapshot.security_id == SECURITY_ID


def test_get_market_snapshot_raises_when_not_found() -> None:
    provider = make_provider(FakeClient(spot_records=[snapshot_row("000001")]))

    with pytest.raises(MarketDataUnavailableError, match="not found"):
        provider.get_market_snapshot(SECURITY_ID)


def test_get_market_snapshot_rejects_duplicate_code() -> None:
    provider = make_provider(FakeClient(spot_records=[snapshot_row(), snapshot_row()]))

    with pytest.raises(MarketDataMappingError, match="duplicate"):
        provider.get_market_snapshot(SECURITY_ID)


def test_provider_rejects_naive_now_provider() -> None:
    provider = AkshareMarketDataProvider(
        client=FakeClient(daily_records=[]),
        now_provider=lambda: datetime(2026, 8, 6, 10, 30),
    )

    with pytest.raises(MarketDataMappingError, match="timezone-aware"):
        provider.get_daily_bars(SECURITY_ID, date(2026, 8, 5), date(2026, 8, 6))


def test_provider_does_not_modify_input_frame_records() -> None:
    records = [daily_row("2026-08-05")]
    original = deepcopy(records)
    provider = make_provider(FakeClient(daily_records=records))

    provider.get_daily_bars(SECURITY_ID, date(2026, 8, 5), date(2026, 8, 5))

    assert records == original


def test_provider_rejects_non_dataframe_like_result() -> None:
    class BadClient(FakeClient):
        def stock_a_spot(self) -> Any:
            return object()

    provider = make_provider(BadClient())

    with pytest.raises(MarketDataMappingError, match="DataFrame-like"):
        provider.list_securities()
