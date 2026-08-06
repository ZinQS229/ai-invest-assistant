"""Common screening interfaces and context."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Protocol

from ai_invest_assistant.domain import DailyBar, Security
from ai_invest_assistant.indicators import IndicatorResult

from .errors import ScreeningError
from .result import RuleResult


@dataclass(frozen=True, slots=True)
class ScreeningContext:
    """Immutable input for screening rules."""

    security: Security
    bars: tuple[DailyBar, ...]
    indicators: Mapping[str, IndicatorResult]

    def __post_init__(self) -> None:
        if not isinstance(self.security, Security):
            raise ScreeningError("security must be a Security")
        if not isinstance(self.bars, tuple):
            raise ScreeningError("bars must be a tuple")
        if not self.bars:
            raise ScreeningError("bars must not be empty")
        for bar in self.bars:
            if bar.security_id != self.security.security_id:
                raise ScreeningError("all bars must match security.security_id")
        if not isinstance(self.indicators, Mapping):
            raise ScreeningError("indicators must be a mapping")
        indicator_map = dict(self.indicators)
        for name, indicator in indicator_map.items():
            if not isinstance(name, str) or not name.strip():
                raise ScreeningError("indicator names must not be blank")
            if not isinstance(indicator, IndicatorResult):
                raise ScreeningError("indicators must contain IndicatorResult values")
            if indicator.security_id != self.security.security_id:
                raise ScreeningError("indicator security_id must match security.security_id")
        object.__setattr__(self, "indicators", MappingProxyType(indicator_map))


class ScreeningRule(Protocol):
    """Common interface for auditable screening rules."""

    @property
    def name(self) -> str:
        """Stable rule name."""
        ...

    def evaluate(self, context: ScreeningContext) -> RuleResult:
        """Evaluate a screening context."""
        ...
