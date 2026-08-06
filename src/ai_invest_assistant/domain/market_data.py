"""Infrastructure-independent market-data domain models."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from .common import (
    Adjustment,
    DataSource,
    _require_aware_datetime,
    _require_date,
    _require_decimal,
)
from .errors import DomainError
from .security import SecurityId

ZERO = Decimal("0")


@dataclass(frozen=True, slots=True)
class DailyBar:
    """Validated end-of-day prices and trading activity for one security."""

    security_id: SecurityId
    trade_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    previous_close: Decimal | None
    volume: int
    turnover: Decimal
    adjustment: Adjustment
    source: DataSource
    observed_at: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.security_id, SecurityId):
            raise DomainError("security_id must be a SecurityId")
        _require_date(self.trade_date, "trade_date")
        for field_name in ("open", "high", "low", "close"):
            _require_decimal(
                getattr(self, field_name), field_name, minimum=ZERO, minimum_inclusive=False
            )
        if self.previous_close is not None:
            _require_decimal(
                self.previous_close,
                "previous_close",
                minimum=ZERO,
                minimum_inclusive=False,
            )
        if self.high < max(self.open, self.close, self.low):
            raise DomainError("high must not be lower than open, close, or low")
        if self.low > min(self.open, self.close):
            raise DomainError("low must not be higher than open or close")
        if not isinstance(self.volume, int) or isinstance(self.volume, bool) or self.volume < 0:
            raise DomainError("volume must be a non-negative integer")
        _require_decimal(self.turnover, "turnover", minimum=ZERO)
        if not isinstance(self.adjustment, Adjustment):
            raise DomainError("adjustment must be an Adjustment")
        if not isinstance(self.source, DataSource):
            raise DomainError("source must be a DataSource")
        _require_aware_datetime(self.observed_at, "observed_at")
        if self.observed_at.date() < self.trade_date:
            raise DomainError("observed_at date cannot be earlier than trade_date")

    @property
    def change(self) -> Decimal | None:
        """Absolute close change, or None when no previous close is available."""
        if self.previous_close is None:
            return None
        return self.close - self.previous_close

    @property
    def change_percent(self) -> Decimal | None:
        """Percentage close change, or None when no previous close is available."""
        change = self.change
        if change is None or self.previous_close is None:
            return None
        return change / self.previous_close * Decimal("100")


@dataclass(frozen=True, slots=True)
class MarketSnapshot:
    """Latest observed market state for one security."""

    security_id: SecurityId
    last_price: Decimal
    change_percent: Decimal | None
    volume: int
    turnover: Decimal
    source: DataSource
    observed_at: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.security_id, SecurityId):
            raise DomainError("security_id must be a SecurityId")
        _require_decimal(self.last_price, "last_price", minimum=ZERO, minimum_inclusive=False)
        if self.change_percent is not None:
            _require_decimal(self.change_percent, "change_percent")
        if not isinstance(self.volume, int) or isinstance(self.volume, bool) or self.volume < 0:
            raise DomainError("volume must be a non-negative integer")
        _require_decimal(self.turnover, "turnover", minimum=ZERO)
        if not isinstance(self.source, DataSource):
            raise DomainError("source must be a DataSource")
        _require_aware_datetime(self.observed_at, "observed_at")
