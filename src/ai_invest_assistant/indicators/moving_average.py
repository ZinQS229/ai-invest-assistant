"""Moving average indicators."""

from dataclasses import dataclass
from decimal import Decimal

from ai_invest_assistant.domain import DailyBar

from .common import require_positive_integer_window, require_valid_bars
from .result import IndicatorResult, IndicatorValue


@dataclass(frozen=True, slots=True)
class SimpleMovingAverage:
    """Simple moving average over closing prices."""

    window: int

    def __post_init__(self) -> None:
        require_positive_integer_window(self.window)

    def calculate(self, bars: tuple[DailyBar, ...]) -> IndicatorResult:
        """Calculate SMA values aligned with input bars."""
        security_id = require_valid_bars(bars)
        values: list[IndicatorValue] = []
        rolling_sum = Decimal("0")

        for index, bar in enumerate(bars):
            rolling_sum += bar.close
            if index >= self.window:
                rolling_sum -= bars[index - self.window].close
            if index + 1 < self.window:
                values.append(None)
            else:
                values.append(rolling_sum / Decimal(self.window))

        return IndicatorResult(
            name="SMA",
            security_id=security_id,
            values=tuple(values),
            parameters={"window": self.window, "price": "close"},
        )


@dataclass(frozen=True, slots=True)
class ExponentialMovingAverage:
    """Exponential moving average over closing prices."""

    window: int

    def __post_init__(self) -> None:
        require_positive_integer_window(self.window)

    def calculate(self, bars: tuple[DailyBar, ...]) -> IndicatorResult:
        """Calculate EMA values aligned with input bars."""
        security_id = require_valid_bars(bars)
        values: list[IndicatorValue] = []
        rolling_sum = Decimal("0")
        multiplier = Decimal("2") / Decimal(self.window + 1)
        previous_ema: Decimal | None = None

        for index, bar in enumerate(bars):
            rolling_sum += bar.close
            if index + 1 < self.window:
                values.append(None)
                continue
            if index + 1 == self.window:
                previous_ema = rolling_sum / Decimal(self.window)
                values.append(previous_ema)
                continue
            if previous_ema is None:
                raise ValueError("EMA initialization failed")
            previous_ema = (bar.close - previous_ema) * multiplier + previous_ema
            values.append(previous_ema)

        return IndicatorResult(
            name="EMA",
            security_id=security_id,
            values=tuple(values),
            parameters={"window": self.window, "price": "close"},
        )
