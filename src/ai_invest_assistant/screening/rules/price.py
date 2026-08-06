"""Price screening rules."""

from dataclasses import dataclass
from decimal import Decimal

from ai_invest_assistant.screening.base import ScreeningContext
from ai_invest_assistant.screening.errors import ScreeningError
from ai_invest_assistant.screening.result import RuleResult, failed_result, passed_result


@dataclass(frozen=True, slots=True)
class DistanceFromRecentHighRule:
    """Pass when latest close is close enough to the recent closing high."""

    lookback_days: int
    max_distance_percent: Decimal

    @property
    def name(self) -> str:
        """Stable rule name."""
        return "distance_from_recent_high"

    def __post_init__(self) -> None:
        if not isinstance(self.lookback_days, int) or isinstance(self.lookback_days, bool):
            raise ScreeningError("lookback_days must be an integer")
        if self.lookback_days <= 0:
            raise ScreeningError("lookback_days must be greater than 0")
        if not isinstance(self.max_distance_percent, Decimal):
            raise ScreeningError("max_distance_percent must be a Decimal")
        if not self.max_distance_percent.is_finite() or self.max_distance_percent < Decimal("0"):
            raise ScreeningError("max_distance_percent must be a non-negative finite Decimal")

    def evaluate(self, context: ScreeningContext) -> RuleResult:
        """Evaluate latest close distance from the recent highest close."""
        recent_bars = context.bars[-self.lookback_days :]
        latest_close = context.bars[-1].close
        recent_high = max(bar.close for bar in recent_bars)
        distance_percent = (recent_high - latest_close) / recent_high * Decimal("100")
        if distance_percent <= self.max_distance_percent:
            return passed_result(
                self.name,
                f"latest close is {distance_percent}% below recent high {recent_high}",
            )
        return failed_result(
            self.name,
            f"latest close is {distance_percent}% below recent high {recent_high}",
        )
