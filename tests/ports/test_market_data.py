"""Tests for the market data provider port."""

from datetime import UTC, date, datetime
from decimal import Decimal

from ai_invest_assistant.domain import (
    Adjustment,
    Currency,
    DailyBar,
    DataSource,
    Market,
    MarketSnapshot,
    Security,
    SecurityId,
)
from ai_invest_assistant.ports import MarketDataProvider


class FakeMarketDataProvider:
    """Simple structural implementation of the port."""

    def list_securities(self) -> tuple[Security, ...]:
        return (
            Security(
                security_id=SecurityId(Market.SHANGHAI, "600519"),
                name="贵州茅台",
                currency=Currency.CNY,
            ),
        )

    def get_daily_bars(
        self,
        security_id: SecurityId,
        start_date: date,
        end_date: date,
        adjustment: Adjustment = Adjustment.NONE,
    ) -> tuple[DailyBar, ...]:
        return (
            DailyBar(
                security_id=security_id,
                trade_date=start_date,
                open=Decimal("10"),
                high=Decimal("11"),
                low=Decimal("9"),
                close=Decimal("10.5"),
                previous_close=None,
                volume=100,
                turnover=Decimal("1000"),
                adjustment=adjustment,
                source=DataSource.AKSHARE,
                observed_at=datetime(2026, 8, 6, tzinfo=UTC),
            ),
        )

    def get_market_snapshot(self, security_id: SecurityId) -> MarketSnapshot:
        return MarketSnapshot(
            security_id=security_id,
            last_price=Decimal("10.5"),
            change_percent=Decimal("1.2"),
            volume=100,
            turnover=Decimal("1000"),
            source=DataSource.AKSHARE,
            observed_at=datetime(2026, 8, 6, tzinfo=UTC),
        )


def test_port_can_be_satisfied_by_fake_provider() -> None:
    provider: MarketDataProvider = FakeMarketDataProvider()
    security_id = SecurityId(Market.SHANGHAI, "600519")

    assert provider.list_securities()[0].security_id == security_id
    assert provider.get_daily_bars(security_id, date(2026, 8, 5), date(2026, 8, 5))
    assert provider.get_market_snapshot(security_id).security_id == security_id
