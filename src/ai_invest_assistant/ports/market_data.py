"""Market data provider port."""

from datetime import date
from typing import Protocol

from ai_invest_assistant.domain import Adjustment, DailyBar, MarketSnapshot, Security, SecurityId


class MarketDataProvider(Protocol):
    """Boundary for retrieving normalized market data domain objects."""

    def list_securities(self) -> tuple[Security, ...]:
        """Return supported securities as immutable domain objects."""
        ...

    def get_daily_bars(
        self,
        security_id: SecurityId,
        start_date: date,
        end_date: date,
        adjustment: Adjustment = Adjustment.NONE,
    ) -> tuple[DailyBar, ...]:
        """Return daily bars for an inclusive date range."""
        ...

    def get_market_snapshot(
        self,
        security_id: SecurityId,
    ) -> MarketSnapshot:
        """Return the latest market snapshot for one security."""
        ...
