"""SQLite implementation of DailyBarRepository."""

import sqlite3
from datetime import UTC, date, datetime
from decimal import Decimal

from ai_invest_assistant.domain import (
    Adjustment,
    DailyBar,
    DataSource,
    Market,
    SecurityId,
)
from ai_invest_assistant.ports import DailyBarRepository

DailyBarRow = tuple[
    str,
    str,
    str,
    str,
    str,
    str,
    str,
    str | None,
    int,
    str,
    str,
    str,
    str,
]


class SqliteDailyBarRepository(DailyBarRepository):
    """Persist DailyBar domain objects in SQLite."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection
        self._connection.row_factory = sqlite3.Row
        self._initialize_schema()

    def save(self, bars: tuple[DailyBar, ...]) -> None:
        """Persist bars using the repository unique key as an upsert key."""
        rows = [_bar_to_row(bar) for bar in bars]
        with self._connection:
            self._connection.executemany(
                """
                INSERT INTO daily_bars (
                    market,
                    code,
                    trade_date,
                    open,
                    high,
                    low,
                    close,
                    previous_close,
                    volume,
                    turnover,
                    adjustment,
                    source,
                    observed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(market, code, trade_date, adjustment) DO UPDATE SET
                    open = excluded.open,
                    high = excluded.high,
                    low = excluded.low,
                    close = excluded.close,
                    previous_close = excluded.previous_close,
                    volume = excluded.volume,
                    turnover = excluded.turnover,
                    source = excluded.source,
                    observed_at = excluded.observed_at
                """,
                rows,
            )

    def find(
        self,
        security_id: SecurityId,
        start_date: date,
        end_date: date,
    ) -> tuple[DailyBar, ...]:
        """Return bars for the security and inclusive date range."""
        cursor = self._connection.execute(
            """
            SELECT
                market,
                code,
                trade_date,
                open,
                high,
                low,
                close,
                previous_close,
                volume,
                turnover,
                adjustment,
                source,
                observed_at
            FROM daily_bars
            WHERE market = ?
              AND code = ?
              AND trade_date >= ?
              AND trade_date <= ?
            ORDER BY trade_date ASC, adjustment ASC
            """,
            (
                security_id.market.value,
                security_id.code,
                start_date.isoformat(),
                end_date.isoformat(),
            ),
        )
        return tuple(_row_to_bar(row) for row in cursor.fetchall())

    def latest_trade_date(self, security_id: SecurityId) -> date | None:
        """Return the latest persisted trade date for a security."""
        cursor = self._connection.execute(
            """
            SELECT MAX(trade_date) AS latest_trade_date
            FROM daily_bars
            WHERE market = ?
              AND code = ?
            """,
            (security_id.market.value, security_id.code),
        )
        value = cursor.fetchone()["latest_trade_date"]
        if value is None:
            return None
        return date.fromisoformat(value)

    def _initialize_schema(self) -> None:
        with self._connection:
            self._connection.execute(
                """
                CREATE TABLE IF NOT EXISTS daily_bars (
                    market TEXT NOT NULL,
                    code TEXT NOT NULL,
                    trade_date TEXT NOT NULL,
                    open TEXT NOT NULL,
                    high TEXT NOT NULL,
                    low TEXT NOT NULL,
                    close TEXT NOT NULL,
                    previous_close TEXT,
                    volume INTEGER NOT NULL,
                    turnover TEXT NOT NULL,
                    adjustment TEXT NOT NULL,
                    source TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    PRIMARY KEY (market, code, trade_date, adjustment)
                )
                """
            )


def _bar_to_row(bar: DailyBar) -> DailyBarRow:
    return (
        bar.security_id.market.value,
        bar.security_id.code,
        bar.trade_date.isoformat(),
        str(bar.open),
        str(bar.high),
        str(bar.low),
        str(bar.close),
        str(bar.previous_close) if bar.previous_close is not None else None,
        bar.volume,
        str(bar.turnover),
        bar.adjustment.value,
        bar.source.value,
        bar.observed_at.astimezone(UTC).isoformat(),
    )


def _row_to_bar(row: sqlite3.Row) -> DailyBar:
    return DailyBar(
        security_id=SecurityId(Market(row["market"]), row["code"]),
        trade_date=date.fromisoformat(row["trade_date"]),
        open=Decimal(row["open"]),
        high=Decimal(row["high"]),
        low=Decimal(row["low"]),
        close=Decimal(row["close"]),
        previous_close=(
            Decimal(row["previous_close"]) if row["previous_close"] is not None else None
        ),
        volume=row["volume"],
        turnover=Decimal(row["turnover"]),
        adjustment=Adjustment(row["adjustment"]),
        source=DataSource(row["source"]),
        observed_at=datetime.fromisoformat(row["observed_at"]).astimezone(UTC),
    )
