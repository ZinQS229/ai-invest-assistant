"""MarketDataProvider implementation backed by TdxQuant."""

from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, Protocol

from ai_invest_assistant.domain import Adjustment, DailyBar, MarketSnapshot, Security, SecurityId
from ai_invest_assistant.ports import MarketDataProvider

from .client import TdxQuantClient
from .errors import TdxQuantMappingError, TdxQuantUnavailableError
from .mapper import (
    FIELD_AMOUNT,
    FIELD_CLOSE,
    FIELD_HIGH,
    FIELD_LOW,
    FIELD_OPEN,
    FIELD_VOLUME,
    adjustment_to_tdxquant,
    map_daily_bars,
    map_daily_bars_by_security,
    map_market_snapshot,
    security_id_to_tdx_symbol,
)


class TdxQuantDataClient(Protocol):
    """Raw TdxQuant client shape required by the provider."""

    def get_market_data(
        self,
        *,
        stock_list: list[str],
        start_time: str,
        end_time: str,
        period: str,
        count: int,
        dividend_type: str,
        field_list: list[str],
        fill_data: bool,
    ) -> Any:
        """Return raw TdxQuant K-line data."""
        ...

    def get_market_snapshot(self, *, stock_code: str) -> Any:
        """Return raw TdxQuant snapshot data."""
        ...


class TdxQuantMarketDataProvider(MarketDataProvider):
    """Normalize TdxQuant market data behind the MarketDataProvider port."""

    def __init__(
        self,
        client: TdxQuantDataClient | None = None,
        securities: tuple[Security, ...] = (),
        now_provider: Callable[[], datetime] | None = None,
        amount_multiplier: Decimal = Decimal("10000"),
    ) -> None:
        self._client = client if client is not None else TdxQuantClient()
        self._securities = securities
        self._now_provider = now_provider if now_provider is not None else lambda: datetime.now(UTC)
        self._amount_multiplier = amount_multiplier

    def list_securities(self) -> tuple[Security, ...]:
        return tuple(sorted(self._securities, key=lambda security: str(security.security_id)))

    def get_daily_bars(
        self,
        security_id: SecurityId,
        start_date: date,
        end_date: date,
        adjustment: Adjustment = Adjustment.NONE,
    ) -> tuple[DailyBar, ...]:
        if start_date > end_date:
            raise ValueError("start_date cannot be later than end_date")
        raw_data = self._client.get_market_data(
            stock_list=[security_id_to_tdx_symbol(security_id)],
            start_time=start_date.strftime("%Y%m%d"),
            end_time=end_date.strftime("%Y%m%d"),
            period="1d",
            count=-1,
            dividend_type=adjustment_to_tdxquant(adjustment),
            field_list=[
                FIELD_OPEN,
                FIELD_HIGH,
                FIELD_LOW,
                FIELD_CLOSE,
                FIELD_VOLUME,
                FIELD_AMOUNT,
            ],
            fill_data=True,
        )
        if not isinstance(raw_data, dict):
            raise TdxQuantMappingError("TdxQuant market data must be a mapping")
        bars = map_daily_bars(
            raw_data,
            security_id=security_id,
            adjustment=adjustment,
            observed_at=self._aware_now(),
            amount_multiplier=self._amount_multiplier,
        )
        _reject_duplicate_trade_dates(security_id, bars)
        return bars

    def get_daily_bars_batch(
        self,
        security_ids: tuple[SecurityId, ...],
        start_date: date,
        end_date: date,
        adjustment: Adjustment = Adjustment.NONE,
    ) -> dict[SecurityId, tuple[DailyBar, ...]]:
        """Return daily bars for multiple securities using one TdxQuant request."""
        if start_date > end_date:
            raise ValueError("start_date cannot be later than end_date")
        if not security_ids:
            return {}
        raw_data = self._client.get_market_data(
            stock_list=[security_id_to_tdx_symbol(security_id) for security_id in security_ids],
            start_time=start_date.strftime("%Y%m%d"),
            end_time=end_date.strftime("%Y%m%d"),
            period="1d",
            count=-1,
            dividend_type=adjustment_to_tdxquant(adjustment),
            field_list=[
                FIELD_OPEN,
                FIELD_HIGH,
                FIELD_LOW,
                FIELD_CLOSE,
                FIELD_VOLUME,
                FIELD_AMOUNT,
            ],
            fill_data=True,
        )
        if not isinstance(raw_data, dict):
            raise TdxQuantMappingError("TdxQuant market data must be a mapping")
        bars_by_security = map_daily_bars_by_security(
            raw_data,
            security_ids=security_ids,
            adjustment=adjustment,
            observed_at=self._aware_now(),
            amount_multiplier=self._amount_multiplier,
        )
        for security_id, bars in bars_by_security.items():
            _reject_duplicate_trade_dates(security_id, bars)
        return bars_by_security

    def get_market_snapshot(self, security_id: SecurityId) -> MarketSnapshot:
        raw_snapshot = self._client.get_market_snapshot(
            stock_code=security_id_to_tdx_symbol(security_id)
        )
        if not isinstance(raw_snapshot, dict):
            raise TdxQuantMappingError("TdxQuant market snapshot must be a mapping")
        return map_market_snapshot(
            raw_snapshot,
            security_id=security_id,
            observed_at=self._aware_now(),
            amount_multiplier=self._amount_multiplier,
        )

    def _aware_now(self) -> datetime:
        observed_at = self._now_provider()
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise TdxQuantMappingError("now_provider must return a timezone-aware datetime")
        return observed_at


def require_tdxquant_securities(securities: tuple[Security, ...]) -> tuple[Security, ...]:
    """Require a non-empty security list for TdxQuant provider bootstrap."""
    if not securities:
        raise TdxQuantUnavailableError("TdxQuant provider requires a security list")
    return securities


def _reject_duplicate_trade_dates(security_id: SecurityId, bars: tuple[DailyBar, ...]) -> None:
    seen_dates: set[date] = set()
    for bar in bars:
        if bar.trade_date in seen_dates:
            raise TdxQuantMappingError(
                f"duplicate daily bar trade date for {security_id}: {bar.trade_date}"
            )
        seen_dates.add(bar.trade_date)
