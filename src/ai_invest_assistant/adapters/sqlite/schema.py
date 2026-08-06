"""SQLite schema initialization utilities."""

import sqlite3


class SqliteSchemaInitializer:
    """Initialize SQLite schema outside repository implementations."""

    def initialize(self, connection: sqlite3.Connection) -> None:
        """Create tables required by SQLite repositories."""
        with connection:
            connection.execute(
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
