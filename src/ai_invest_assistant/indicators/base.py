"""Common indicator interface."""

from typing import Protocol

from ai_invest_assistant.domain import DailyBar

from .result import IndicatorResult


class Indicator(Protocol):
    """Unified calculation interface for all indicators."""

    def calculate(self, bars: tuple[DailyBar, ...]) -> IndicatorResult:
        """Calculate an indicator result from ordered daily bars."""
        ...
