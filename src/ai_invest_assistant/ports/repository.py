"""Persistence repository ports."""

from datetime import date
from typing import Protocol

from ai_invest_assistant.domain import DailyBar, SecurityId


class DailyBarRepository(Protocol):
    """Persistence boundary for daily market bars."""

    def save(self, bars: tuple[DailyBar, ...]) -> None:
        """Persist daily bars."""
        ...

    def find(
        self,
        security_id: SecurityId,
        start_date: date,
        end_date: date,
    ) -> tuple[DailyBar, ...]:
        """Return bars for an inclusive date range."""
        ...

    def latest_trade_date(self, security_id: SecurityId) -> date | None:
        """Return the latest persisted trade date for a security."""
        ...
