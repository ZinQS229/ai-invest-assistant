"""Shared domain value types and invariant validation."""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum, unique

from .errors import DomainError


@unique
class Currency(StrEnum):
    """Currency used to express monetary values."""

    CNY = "CNY"
    HKD = "HKD"
    USD = "USD"


@unique
class Market(StrEnum):
    """Supported securities markets."""

    SHANGHAI = "SH"
    SHENZHEN = "SZ"
    BEIJING = "BJ"


@unique
class DataSource(StrEnum):
    """Origin of externally observed domain data."""

    AKSHARE = "AKSHARE"
    TDXQUANT = "TDXQUANT"


@unique
class Adjustment(StrEnum):
    """Price adjustment applied to market data."""

    NONE = "NONE"
    FORWARD = "FORWARD"
    BACKWARD = "BACKWARD"


def _require_decimal(
    value: Decimal,
    field_name: str,
    *,
    minimum: Decimal | None = None,
    maximum: Decimal | None = None,
    minimum_inclusive: bool = True,
    maximum_inclusive: bool = True,
) -> None:
    """Require a finite Decimal within optional bounds."""
    if not isinstance(value, Decimal):
        raise DomainError(f"{field_name} must be a Decimal")
    if not value.is_finite():
        raise DomainError(f"{field_name} must be finite")
    if minimum is not None:
        below_minimum = value < minimum if minimum_inclusive else value <= minimum
        if below_minimum:
            operator = "at least" if minimum_inclusive else "greater than"
            raise DomainError(f"{field_name} must be {operator} {minimum}")
    if maximum is not None:
        above_maximum = value > maximum if maximum_inclusive else value >= maximum
        if above_maximum:
            operator = "at most" if maximum_inclusive else "less than"
            raise DomainError(f"{field_name} must be {operator} {maximum}")


def _require_aware_datetime(value: datetime, field_name: str) -> None:
    """Require a datetime whose UTC offset is defined."""
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise DomainError(f"{field_name} must be a timezone-aware datetime")


def _require_date(value: date, field_name: str) -> None:
    """Require a calendar date rather than a datetime."""
    if not isinstance(value, date) or isinstance(value, datetime):
        raise DomainError(f"{field_name} must be a date")


def _require_non_blank(value: str, field_name: str) -> None:
    """Require a non-empty string containing a visible character."""
    if not isinstance(value, str) or not value.strip():
        raise DomainError(f"{field_name} must not be blank")


def _require_string_tuple(
    values: tuple[str, ...], field_name: str, *, required: bool = False
) -> None:
    """Require an immutable tuple containing only non-blank strings."""
    if not isinstance(values, tuple):
        raise DomainError(f"{field_name} must be a tuple")
    if required and not values:
        raise DomainError(f"{field_name} must contain at least one item")
    for index, value in enumerate(values):
        _require_non_blank(value, f"{field_name}[{index}]")
