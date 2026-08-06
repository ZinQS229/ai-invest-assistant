"""Tests for the SQLite DailyBar repository."""

import sqlite3
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal

from ai_invest_assistant.adapters.sqlite import SqliteDailyBarRepository, SqliteSchemaInitializer
from ai_invest_assistant.domain import Adjustment, DailyBar, DataSource, Market, SecurityId

SECURITY_ID = SecurityId(Market.SHANGHAI, "600519")


def make_bar(**changes: object) -> DailyBar:
    values: dict[str, object] = {
        "security_id": SECURITY_ID,
        "trade_date": date(2026, 8, 5),
        "open": Decimal("10.10"),
        "high": Decimal("11.00"),
        "low": Decimal("9.90"),
        "close": Decimal("10.50"),
        "previous_close": Decimal("10.00"),
        "volume": 1000,
        "turnover": Decimal("10500.50"),
        "adjustment": Adjustment.NONE,
        "source": DataSource.AKSHARE,
        "observed_at": datetime(2026, 8, 6, 10, 30, tzinfo=UTC),
    }
    values.update(changes)
    return DailyBar(**values)  # type: ignore[arg-type]


def make_repository() -> tuple[sqlite3.Connection, SqliteDailyBarRepository]:
    connection = sqlite3.connect(":memory:")
    SqliteSchemaInitializer().initialize(connection)
    return connection, SqliteDailyBarRepository(connection)


def test_save_and_find_round_trips_daily_bar() -> None:
    _, repository = make_repository()
    bar = make_bar()

    repository.save((bar,))

    assert repository.find(SECURITY_ID, date(2026, 8, 5), date(2026, 8, 5)) == (bar,)


def test_repository_does_not_initialize_schema() -> None:
    connection = sqlite3.connect(":memory:")
    repository = SqliteDailyBarRepository(connection)

    try:
        repository.save((make_bar(),))
    except sqlite3.OperationalError as exc:
        assert "no such table" in str(exc)
    else:
        raise AssertionError("repository unexpectedly initialized schema")


def test_find_returns_empty_tuple_when_no_rows_match() -> None:
    _, repository = make_repository()

    assert repository.find(SECURITY_ID, date(2026, 8, 5), date(2026, 8, 5)) == ()


def test_find_returns_rows_sorted_by_trade_date() -> None:
    _, repository = make_repository()
    later = make_bar(
        trade_date=date(2026, 8, 6),
        observed_at=datetime(2026, 8, 6, 10, 30, tzinfo=UTC),
    )
    earlier = make_bar(trade_date=date(2026, 8, 5))

    repository.save((later, earlier))

    bars = repository.find(SECURITY_ID, date(2026, 8, 5), date(2026, 8, 6))

    assert [bar.trade_date for bar in bars] == [date(2026, 8, 5), date(2026, 8, 6)]


def test_duplicate_write_uses_unique_key_without_creating_extra_row() -> None:
    connection, repository = make_repository()
    original = make_bar(close=Decimal("10.50"))
    updated = make_bar(close=Decimal("10.60"))

    repository.save((original,))
    repository.save((updated,))

    row_count = connection.execute("SELECT COUNT(*) FROM daily_bars").fetchone()[0]
    bars = repository.find(SECURITY_ID, date(2026, 8, 5), date(2026, 8, 5))

    assert row_count == 1
    assert bars[0].close == Decimal("10.60")


def test_unique_key_allows_different_adjustments_for_same_trade_date() -> None:
    connection, repository = make_repository()
    repository.save(
        (
            make_bar(adjustment=Adjustment.NONE),
            make_bar(adjustment=Adjustment.FORWARD),
        )
    )

    row_count = connection.execute("SELECT COUNT(*) FROM daily_bars").fetchone()[0]
    bars = repository.find(SECURITY_ID, date(2026, 8, 5), date(2026, 8, 5))

    assert row_count == 2
    assert {bar.adjustment for bar in bars} == {Adjustment.NONE, Adjustment.FORWARD}


def test_decimal_values_are_stored_as_text_and_restored_exactly() -> None:
    connection, repository = make_repository()
    bar = make_bar(open=Decimal("10.100"), turnover=Decimal("1234567890.123456789"))

    repository.save((bar,))

    row = connection.execute("SELECT open, turnover FROM daily_bars").fetchone()
    restored = repository.find(SECURITY_ID, date(2026, 8, 5), date(2026, 8, 5))[0]

    assert row["open"] == "10.100"
    assert row["turnover"] == "1234567890.123456789"
    assert restored.open == Decimal("10.100")
    assert restored.turnover == Decimal("1234567890.123456789")


def test_previous_close_none_round_trips_as_null() -> None:
    connection, repository = make_repository()
    bar = make_bar(previous_close=None)

    repository.save((bar,))

    row = connection.execute("SELECT previous_close FROM daily_bars").fetchone()
    restored = repository.find(SECURITY_ID, date(2026, 8, 5), date(2026, 8, 5))[0]

    assert row["previous_close"] is None
    assert restored.previous_close is None


def test_observed_at_is_stored_and_restored_as_utc_iso8601() -> None:
    connection, repository = make_repository()
    local_time = datetime(2026, 8, 6, 18, 30, tzinfo=timezone(timedelta(hours=8)))
    bar = make_bar(observed_at=local_time)

    repository.save((bar,))

    row = connection.execute("SELECT observed_at FROM daily_bars").fetchone()
    restored = repository.find(SECURITY_ID, date(2026, 8, 5), date(2026, 8, 5))[0]

    assert row["observed_at"] == "2026-08-06T10:30:00+00:00"
    assert restored.observed_at == datetime(2026, 8, 6, 10, 30, tzinfo=UTC)


def test_latest_trade_date_returns_latest_or_none() -> None:
    _, repository = make_repository()

    assert repository.latest_trade_date(SECURITY_ID) is None

    repository.save(
        (
            make_bar(trade_date=date(2026, 8, 5)),
            make_bar(
                trade_date=date(2026, 8, 6),
                observed_at=datetime(2026, 8, 6, 10, 30, tzinfo=UTC),
            ),
        )
    )

    assert repository.latest_trade_date(SECURITY_ID) == date(2026, 8, 6)
