"""Shared screening test fixtures."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from ai_invest_assistant.domain import (
    Adjustment,
    Currency,
    DailyBar,
    DataSource,
    Market,
    Security,
    SecurityId,
)
from ai_invest_assistant.indicators import IndicatorResult
from ai_invest_assistant.screening import ScreeningContext

SECURITY_ID = SecurityId(Market.SHANGHAI, "600519")
OTHER_SECURITY_ID = SecurityId(Market.SHENZHEN, "000001")
SECURITY = Security(SECURITY_ID, "贵州茅台", Currency.CNY)
OTHER_SECURITY = Security(OTHER_SECURITY_ID, "平安银行", Currency.CNY)
OBSERVED_AT = datetime(2026, 8, 10, 10, 30, tzinfo=UTC)


def make_bar(
    *,
    index: int,
    close: Decimal,
    turnover: Decimal = Decimal("1000000"),
    security_id: SecurityId = SECURITY_ID,
) -> DailyBar:
    trade_date = date(2026, 1, 1) + timedelta(days=index)
    return DailyBar(
        security_id=security_id,
        trade_date=trade_date,
        open=close,
        high=close,
        low=close,
        close=close,
        previous_close=None,
        volume=1000 + index,
        turnover=turnover,
        adjustment=Adjustment.NONE,
        source=DataSource.AKSHARE,
        observed_at=OBSERVED_AT,
    )


def make_bars(closes: list[str], security_id: SecurityId = SECURITY_ID) -> tuple[DailyBar, ...]:
    return tuple(
        make_bar(index=index, close=Decimal(close), security_id=security_id)
        for index, close in enumerate(closes)
    )


def make_indicator(
    name: str,
    values: tuple[Decimal | None, ...],
    security_id: SecurityId = SECURITY_ID,
) -> IndicatorResult:
    return IndicatorResult(
        name=name,
        security_id=security_id,
        values=values,
        parameters={"window": 5, "price": "close"},
    )


def make_context(
    *,
    bars: tuple[DailyBar, ...] | None = None,
    indicators: dict[str, IndicatorResult] | None = None,
    security: Security = SECURITY,
) -> ScreeningContext:
    return ScreeningContext(
        security=security,
        bars=bars if bars is not None else make_bars(["10", "11", "12"]),
        indicators=indicators if indicators is not None else {},
    )
