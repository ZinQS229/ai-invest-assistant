"""Trend screening rules."""

from dataclasses import dataclass
from decimal import Decimal

from ai_invest_assistant.indicators import IndicatorResult
from ai_invest_assistant.screening.base import ScreeningContext
from ai_invest_assistant.screening.errors import ScreeningError
from ai_invest_assistant.screening.result import RuleResult, failed_result, passed_result


@dataclass(frozen=True, slots=True)
class CloseAboveSmaRule:
    """Pass when the latest close is above a selected SMA value."""

    indicator_name: str

    @property
    def name(self) -> str:
        """Stable rule name."""
        return "close_above_sma"

    def __post_init__(self) -> None:
        _require_non_blank(self.indicator_name, "indicator_name")

    def evaluate(self, context: ScreeningContext) -> RuleResult:
        """Evaluate latest close against the latest SMA value."""
        indicator = _require_indicator(context, self.indicator_name)
        latest_value = _latest_indicator_value(indicator)
        latest_close = context.bars[-1].close
        if latest_value is None:
            return failed_result(self.name, f"indicator {self.indicator_name} latest value is None")
        if latest_close > latest_value:
            return passed_result(
                self.name,
                f"latest close {latest_close} is above {self.indicator_name} {latest_value}",
            )
        return failed_result(
            self.name,
            f"latest close {latest_close} is not above {self.indicator_name} {latest_value}",
        )


@dataclass(frozen=True, slots=True)
class SmaAlignmentRule:
    """Pass when selected SMA values are strictly descending."""

    indicator_names: tuple[str, ...]

    @property
    def name(self) -> str:
        """Stable rule name."""
        return "sma_alignment"

    def __post_init__(self) -> None:
        if not isinstance(self.indicator_names, tuple):
            raise ScreeningError("indicator_names must be a tuple")
        if len(self.indicator_names) < 2:
            raise ScreeningError("indicator_names must contain at least two items")
        seen_names: set[str] = set()
        for name in self.indicator_names:
            _require_non_blank(name, "indicator_names")
            if name in seen_names:
                raise ScreeningError(f"duplicate indicator name: {name}")
            seen_names.add(name)

    def evaluate(self, context: ScreeningContext) -> RuleResult:
        """Evaluate strict SMA alignment using latest values."""
        latest_values: list[Decimal] = []
        for indicator_name in self.indicator_names:
            indicator = _require_indicator(context, indicator_name)
            latest_value = _latest_indicator_value(indicator)
            if latest_value is None:
                return failed_result(self.name, f"indicator {indicator_name} latest value is None")
            latest_values.append(latest_value)
        aligned = all(
            left > right for left, right in zip(latest_values, latest_values[1:], strict=False)
        )
        if aligned:
            return passed_result(
                self.name,
                f"latest SMA values are aligned for {', '.join(self.indicator_names)}",
            )
        return failed_result(
            self.name,
            f"latest SMA values are not aligned for {', '.join(self.indicator_names)}",
        )


def _require_indicator(context: ScreeningContext, indicator_name: str) -> IndicatorResult:
    try:
        return context.indicators[indicator_name]
    except KeyError as exc:
        raise ScreeningError(f"missing required indicator: {indicator_name}") from exc


def _latest_indicator_value(indicator: IndicatorResult) -> Decimal | None:
    if not indicator.values:
        raise ScreeningError(f"indicator {indicator.name} values must not be empty")
    return indicator.values[-1]


def _require_non_blank(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ScreeningError(f"{field_name} must not be blank")
