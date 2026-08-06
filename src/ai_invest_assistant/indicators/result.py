"""Indicator calculation result."""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType

from ai_invest_assistant.domain import SecurityId

IndicatorValue = Decimal | None
IndicatorParameters = Mapping[str, int | str]


@dataclass(frozen=True, slots=True)
class IndicatorResult:
    """Immutable indicator output aligned one-to-one with input bars."""

    name: str
    security_id: SecurityId
    values: tuple[IndicatorValue, ...]
    parameters: IndicatorParameters

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("name must not be blank")
        if not isinstance(self.security_id, SecurityId):
            raise ValueError("security_id must be a SecurityId")
        if not isinstance(self.values, tuple):
            raise ValueError("values must be a tuple")
        for index, value in enumerate(self.values):
            if value is None:
                continue
            if not isinstance(value, Decimal):
                raise ValueError(f"values[{index}] must be a Decimal or None")
            if not value.is_finite():
                raise ValueError(f"values[{index}] must be finite")
        if not isinstance(self.parameters, Mapping):
            raise ValueError("parameters must be a mapping")
        object.__setattr__(self, "parameters", MappingProxyType(dict(self.parameters)))
