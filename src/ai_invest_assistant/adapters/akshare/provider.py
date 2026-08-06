"""MarketDataProvider implementation backed by AKShare."""

from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime
from typing import Any, Protocol

from ai_invest_assistant.domain import Adjustment, DailyBar, MarketSnapshot, Security, SecurityId
from ai_invest_assistant.ports import MarketDataProvider

from .client import AkshareClient
from .errors import MarketDataMappingError, MarketDataUnavailableError
from .mapper import (
    FIELD_CODE,
    FIELD_SECURITY_CODE,
    adjustment_to_akshare,
    map_daily_bar_row,
    map_market_snapshot_row,
    map_security_row,
)


class AkshareDataClient(Protocol):
    """Raw AKShare client shape required by the provider."""

    def stock_a_spot(self) -> Any:
        """Return raw A-share spot data."""
        ...

    def stock_a_daily(
        self,
        *,
        symbol: str,
        start_date: str,
        end_date: str,
        adjustment: str,
    ) -> Any:
        """Return raw A-share daily data."""
        ...


class AkshareMarketDataProvider(MarketDataProvider):
    """Normalize AKShare market data behind the MarketDataProvider port."""

    def __init__(
        self,
        client: AkshareDataClient | None = None,
        now_provider: Callable[[], datetime] | None = None,
    ) -> None:
        self._client = client if client is not None else AkshareClient()
        self._now_provider = now_provider if now_provider is not None else lambda: datetime.now(UTC)

    def list_securities(self) -> tuple[Security, ...]:
        rows = _records_from_frame(self._client.stock_a_spot())
        securities = tuple(map_security_row(row) for row in rows)
        return tuple(sorted(securities, key=lambda security: str(security.security_id)))

    def get_daily_bars(
        self,
        security_id: SecurityId,
        start_date: date,
        end_date: date,
        adjustment: Adjustment = Adjustment.NONE,
    ) -> tuple[DailyBar, ...]:
        if start_date > end_date:
            raise ValueError("start_date cannot be later than end_date")
        observed_at = self._aware_now()
        frame = self._client.stock_a_daily(
            symbol=security_id.code,
            start_date=start_date.strftime("%Y%m%d"),
            end_date=end_date.strftime("%Y%m%d"),
            adjustment=adjustment_to_akshare(adjustment),
        )
        rows = _records_from_frame(frame)
        bars = tuple(
            map_daily_bar_row(
                row,
                security_id=security_id,
                adjustment=adjustment,
                observed_at=observed_at,
            )
            for row in rows
        )
        sorted_bars = tuple(sorted(bars, key=lambda bar: bar.trade_date))
        seen_dates: set[date] = set()
        for bar in sorted_bars:
            if bar.security_id != security_id:
                raise MarketDataMappingError("mapped daily bar security_id does not match request")
            if bar.trade_date in seen_dates:
                raise MarketDataMappingError(f"duplicate daily bar trade date: {bar.trade_date}")
            seen_dates.add(bar.trade_date)
        return sorted_bars

    def get_market_snapshot(self, security_id: SecurityId) -> MarketSnapshot:
        observed_at = self._aware_now()
        rows = _records_from_frame(self._client.stock_a_spot())
        matches = [row for row in rows if _row_code(row) == security_id.code]
        if not matches:
            raise MarketDataUnavailableError(f"market snapshot not found for {security_id}")
        if len(matches) > 1:
            raise MarketDataMappingError(f"duplicate market snapshot rows for {security_id}")
        snapshot = map_market_snapshot_row(matches[0], observed_at=observed_at)
        if snapshot.security_id != security_id:
            raise MarketDataMappingError("mapped snapshot security_id does not match request")
        return snapshot

    def _aware_now(self) -> datetime:
        observed_at = self._now_provider()
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise MarketDataMappingError("now_provider must return a timezone-aware datetime")
        return observed_at


def _records_from_frame(frame: Any) -> tuple[Mapping[str, Any], ...]:
    try:
        records = frame.to_dict("records")
    except AttributeError as exc:
        raise MarketDataMappingError(
            "AKShare client did not return a DataFrame-like object"
        ) from exc
    if not isinstance(records, list):
        raise MarketDataMappingError("AKShare DataFrame records must be a list")
    return tuple(_record_from_object(record) for record in records)


def _record_from_object(record: object) -> Mapping[str, Any]:
    if not isinstance(record, Mapping):
        raise MarketDataMappingError("AKShare DataFrame record must be a mapping")
    return record


def _row_code(row: Mapping[str, Any]) -> str | None:
    value = row.get(FIELD_CODE, row.get(FIELD_SECURITY_CODE))
    if value is None:
        return None
    code = str(value).strip()
    if "." in code:
        code = code.split(".", maxsplit=1)[0]
    return code.zfill(6) if code.isdigit() else code
