"""Security identity and reference-data domain models."""

from dataclasses import dataclass
from datetime import date

from .common import Currency, Market, _require_date, _require_non_blank
from .errors import DomainError


@dataclass(frozen=True, slots=True)
class SecurityId:
    """Stable exchange-qualified identifier for an A-share security."""

    market: Market
    code: str

    def __post_init__(self) -> None:
        if not isinstance(self.market, Market):
            raise DomainError("market must be a Market")
        if not isinstance(self.code, str) or len(self.code) != 6 or not self.code.isascii():
            raise DomainError("A-share code must contain exactly six ASCII digits")
        if not self.code.isdigit():
            raise DomainError("A-share code must contain exactly six ASCII digits")

    def __str__(self) -> str:
        """Return the exchange-qualified identifier used across the system."""
        return f"{self.code}.{self.market.value}"


@dataclass(frozen=True, slots=True)
class Security:
    """Minimal reference data for a security."""

    security_id: SecurityId
    name: str
    currency: Currency
    listed_on: date | None = None
    delisted_on: date | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.security_id, SecurityId):
            raise DomainError("security_id must be a SecurityId")
        _require_non_blank(self.name, "name")
        if not isinstance(self.currency, Currency):
            raise DomainError("currency must be a Currency")
        if self.listed_on is not None:
            _require_date(self.listed_on, "listed_on")
        if self.delisted_on is not None:
            _require_date(self.delisted_on, "delisted_on")
        if (
            self.listed_on is not None
            and self.delisted_on is not None
            and self.delisted_on < self.listed_on
        ):
            raise DomainError("delisted_on cannot be earlier than listed_on")
