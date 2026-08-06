"""Liquidity screening rules."""

from dataclasses import dataclass
from decimal import Decimal

from ai_invest_assistant.screening.base import ScreeningContext
from ai_invest_assistant.screening.errors import ScreeningError
from ai_invest_assistant.screening.result import RuleResult, failed_result, passed_result


@dataclass(frozen=True, slots=True)
class MinimumTurnoverRule:
    """Pass when the latest bar turnover reaches a threshold."""

    minimum_turnover: Decimal

    @property
    def name(self) -> str:
        """Stable rule name."""
        return "minimum_turnover"

    def __post_init__(self) -> None:
        if not isinstance(self.minimum_turnover, Decimal):
            raise ScreeningError("minimum_turnover must be a Decimal")
        if not self.minimum_turnover.is_finite() or self.minimum_turnover < Decimal("0"):
            raise ScreeningError("minimum_turnover must be a non-negative finite Decimal")

    def evaluate(self, context: ScreeningContext) -> RuleResult:
        """Evaluate latest turnover against the configured threshold."""
        latest_turnover = context.bars[-1].turnover
        if latest_turnover >= self.minimum_turnover:
            return passed_result(
                self.name,
                f"latest turnover {latest_turnover} is at least {self.minimum_turnover}",
            )
        return failed_result(
            self.name,
            f"latest turnover {latest_turnover} is below {self.minimum_turnover}",
        )
