"""Tests for full-market screening runner."""

import csv
import sqlite3
from copy import deepcopy
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from ai_invest_assistant.adapters.sqlite import SqliteDailyBarRepository, SqliteSchemaInitializer
from ai_invest_assistant.application.market_screening import (
    DEFAULT_INDICATOR_KEYS,
    MarketCandidate,
    MarketScreeningConfig,
    MarketScreeningRunner,
    default_indicators,
    default_screening_engine,
    write_candidates_csv,
)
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
from ai_invest_assistant.indicators import IndicatorResult, SimpleMovingAverage
from ai_invest_assistant.screening import RuleResult, ScreeningResult

OBSERVED_AT = datetime(2026, 8, 7, 10, 30, tzinfo=UTC)
START_DATE = date(2026, 1, 1)
END_DATE = date(2026, 3, 31)


class FakeMarketDataProvider:
    def __init__(
        self,
        securities: tuple[Security, ...],
        bars_by_code: dict[str, tuple[DailyBar, ...]],
        failing_codes: set[str] | None = None,
    ) -> None:
        self.securities = securities
        self.bars_by_code = bars_by_code
        self.failing_codes = failing_codes if failing_codes is not None else set()
        self.daily_calls: list[tuple[str, date, date, Adjustment]] = []

    def list_securities(self) -> tuple[Security, ...]:
        return self.securities

    def get_daily_bars(
        self,
        security_id: SecurityId,
        start_date: date,
        end_date: date,
        adjustment: Adjustment = Adjustment.NONE,
    ) -> tuple[DailyBar, ...]:
        self.daily_calls.append((security_id.code, start_date, end_date, adjustment))
        if security_id.code in self.failing_codes:
            raise RuntimeError("upstream failed")
        return tuple(
            bar
            for bar in self.bars_by_code[security_id.code]
            if start_date <= bar.trade_date <= end_date
        )

    def get_market_snapshot(self, security_id: SecurityId) -> MarketSnapshot:
        raise NotImplementedError("not used by market screening tests")


class FakeBatchMarketDataProvider(FakeMarketDataProvider):
    def __init__(
        self,
        securities: tuple[Security, ...],
        bars_by_code: dict[str, tuple[DailyBar, ...]],
    ) -> None:
        super().__init__(securities, bars_by_code)
        self.batch_calls: list[tuple[tuple[str, ...], date, date, Adjustment]] = []

    def get_daily_bars_batch(
        self,
        security_ids: tuple[SecurityId, ...],
        start_date: date,
        end_date: date,
        adjustment: Adjustment = Adjustment.NONE,
    ) -> dict[SecurityId, tuple[DailyBar, ...]]:
        self.batch_calls.append(
            (
                tuple(security_id.code for security_id in security_ids),
                start_date,
                end_date,
                adjustment,
            )
        )
        return {
            security_id: tuple(
                bar
                for bar in self.bars_by_code[security_id.code]
                if start_date <= bar.trade_date <= end_date
            )
            for security_id in security_ids
        }


class SplittingBatchMarketDataProvider(FakeBatchMarketDataProvider):
    def get_daily_bars_batch(
        self,
        security_ids: tuple[SecurityId, ...],
        start_date: date,
        end_date: date,
        adjustment: Adjustment = Adjustment.NONE,
    ) -> dict[SecurityId, tuple[DailyBar, ...]]:
        if len(security_ids) > 2:
            raise RuntimeError("batch too large")
        return super().get_daily_bars_batch(security_ids, start_date, end_date, adjustment)


class CountingIndicator:
    def __init__(self, name: str, values: tuple[Decimal | None, ...]) -> None:
        self.name = name
        self.values = values
        self.calls = 0

    def calculate(self, bars: tuple[DailyBar, ...]) -> IndicatorResult:
        self.calls += 1
        return IndicatorResult(self.name, bars[0].security_id, self.values, {"window": 5})


def make_security(code: str, market: Market = Market.SHANGHAI, name: str | None = None) -> Security:
    return Security(SecurityId(market, code), name or f"Security {code}", Currency.CNY)


def make_bars(
    security: Security,
    *,
    start: date = START_DATE,
    days: int = 90,
    first_close: Decimal = Decimal("10"),
    step: Decimal = Decimal("1"),
    turnover: Decimal = Decimal("600000000"),
) -> tuple[DailyBar, ...]:
    bars: list[DailyBar] = []
    for index in range(days):
        close = first_close + step * Decimal(index)
        bars.append(
            DailyBar(
                security_id=security.security_id,
                trade_date=start + timedelta(days=index),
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
        )
    return tuple(bars)


def make_config(tmp_path: Path, **changes: object) -> MarketScreeningConfig:
    values: dict[str, object] = {
        "start_date": START_DATE,
        "end_date": END_DATE,
        "history_days": 90,
        "top_n": 20,
        "minimum_score": Decimal("75"),
        "adjustment": Adjustment.NONE,
        "output_path": tmp_path / "screening.csv",
    }
    values.update(changes)
    return MarketScreeningConfig(**values)  # type: ignore[arg-type]


def make_repository() -> SqliteDailyBarRepository:
    connection = sqlite3.connect(":memory:")
    SqliteSchemaInitializer().initialize(connection)
    return SqliteDailyBarRepository(connection)


def make_runner(
    provider: FakeMarketDataProvider,
    repository: SqliteDailyBarRepository,
    *,
    indicators: tuple[tuple[str, object], ...] | None = None,
    now: datetime = OBSERVED_AT,
) -> MarketScreeningRunner:
    return MarketScreeningRunner(
        market_data_provider=provider,
        daily_bar_repository=repository,
        screening_engine=default_screening_engine(),
        indicators=indicators if indicators is not None else default_indicators(),  # type: ignore[arg-type]
        now_provider=lambda: now,
    )


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def test_config_accepts_valid_values(tmp_path: Path) -> None:
    config = make_config(tmp_path)

    assert config.effective_start_date == date(2026, 1, 1)


def test_config_uses_history_days_for_effective_start(tmp_path: Path) -> None:
    config = make_config(tmp_path, history_days=10)

    assert config.effective_start_date == date(2026, 3, 22)


@pytest.mark.parametrize(
    "changes",
    [
        {"start_date": END_DATE, "end_date": START_DATE},
        {"history_days": 0},
        {"history_days": True},
        {"top_n": 0},
        {"top_n": False},
        {"minimum_score": Decimal("-1")},
        {"minimum_score": Decimal("101")},
        {"minimum_score": Decimal("NaN")},
        {"minimum_score": 75},
        {"adjustment": "NONE"},
        {"output_path": "screening.csv"},
        {"security_limit": 0},
        {"security_limit": True},
        {"workers": 0},
        {"workers": False},
        {"batch_size": 0},
        {"batch_size": True},
    ],
)
def test_config_rejects_invalid_values(tmp_path: Path, changes: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        make_config(tmp_path, **changes)


def test_default_indicator_keys_match_expected_order() -> None:
    assert tuple(name for name, _ in default_indicators()) == DEFAULT_INDICATOR_KEYS


def test_runner_scans_multiple_securities(tmp_path: Path) -> None:
    first = make_security("600001", name="First")
    second = make_security("600002", name="Second")
    provider = FakeMarketDataProvider(
        (first, second),
        {
            first.security_id.code: make_bars(first),
            second.security_id.code: make_bars(second, first_close=Decimal("20")),
        },
    )

    summary = make_runner(provider, make_repository()).run(make_config(tmp_path))

    assert summary.total_securities == 2
    assert summary.processed == 2
    assert summary.passed == 2
    assert summary.failed == 0
    assert len(summary.candidates) == 2


def test_runner_continues_when_one_security_fails(tmp_path: Path) -> None:
    first = make_security("600001")
    second = make_security("600002")
    provider = FakeMarketDataProvider(
        (first, second),
        {second.security_id.code: make_bars(second)},
        failing_codes={first.security_id.code},
    )

    summary = make_runner(provider, make_repository()).run(make_config(tmp_path))

    assert summary.processed == 1
    assert summary.failed == 1
    assert summary.errors[0].security_id == str(first.security_id)
    assert summary.errors[0].stage == "fetch_daily_bars"


def test_runner_records_all_failures(tmp_path: Path) -> None:
    first = make_security("600001")
    second = make_security("600002")
    provider = FakeMarketDataProvider((first, second), {}, {"600001", "600002"})

    summary = make_runner(provider, make_repository()).run(make_config(tmp_path))

    assert summary.processed == 0
    assert summary.passed == 0
    assert summary.failed == 2
    assert summary.candidates == ()


def test_runner_skips_security_with_no_daily_bars(tmp_path: Path) -> None:
    security = make_security("600001")
    provider = FakeMarketDataProvider((security,), {security.security_id.code: ()})

    summary = make_runner(provider, make_repository()).run(make_config(tmp_path))

    assert summary.processed == 0
    assert summary.passed == 0
    assert summary.skipped == 1
    assert summary.failed == 0
    assert summary.skips[0].security_id == str(security.security_id)
    assert summary.skips[0].stage == "fetch_daily_bars"


def test_runner_handles_empty_security_list(tmp_path: Path) -> None:
    provider = FakeMarketDataProvider((), {})

    summary = make_runner(provider, make_repository()).run(make_config(tmp_path))

    assert summary.total_securities == 0
    assert summary.skipped == 0
    assert summary.candidates == ()
    assert tmp_path.joinpath("screening.csv").exists()


def test_runner_calculates_configured_indicators_once_per_security(tmp_path: Path) -> None:
    security = make_security("600001")
    indicator = CountingIndicator("SMA20", (Decimal("1"),) * 90)
    provider = FakeMarketDataProvider((security,), {security.security_id.code: make_bars(security)})

    make_runner(provider, make_repository(), indicators=(("SMA20", indicator),)).run(
        make_config(tmp_path)
    )

    assert indicator.calls == 1


def test_runner_executes_screening_rules_and_filters_by_score(tmp_path: Path) -> None:
    security = make_security("600001")
    provider = FakeMarketDataProvider(
        (security,),
        {
            security.security_id.code: make_bars(
                security,
                first_close=Decimal("100"),
                step=Decimal("-1"),
                turnover=Decimal("1"),
            )
        },
    )

    summary = make_runner(provider, make_repository()).run(
        make_config(tmp_path, minimum_score=Decimal("100"))
    )

    assert summary.processed == 1
    assert summary.passed == 0
    assert summary.candidates == ()


def test_runner_uses_config_minimum_score_for_candidate_filter(tmp_path: Path) -> None:
    security = make_security("600001")
    provider = FakeMarketDataProvider(
        (security,),
        {
            security.security_id.code: make_bars(
                security,
                first_close=Decimal("100"),
                step=Decimal("-1"),
                turnover=Decimal("1"),
            )
        },
    )

    summary = make_runner(provider, make_repository()).run(
        make_config(tmp_path, minimum_score=Decimal("0"))
    )

    assert summary.passed == 1
    assert len(summary.candidates) == 1
    assert summary.candidates[0].screening_result.passed is False


def test_runner_sorts_candidates_by_score_desc_then_security_id(tmp_path: Path) -> None:
    first = make_security("600002")
    second = make_security("600001")
    provider = FakeMarketDataProvider(
        (first, second),
        {
            first.security_id.code: make_bars(first, turnover=Decimal("1")),
            second.security_id.code: make_bars(second),
        },
    )

    summary = make_runner(provider, make_repository()).run(
        make_config(tmp_path, minimum_score=Decimal("75"))
    )

    assert [candidate.security.security_id.code for candidate in summary.candidates] == [
        "600001",
        "600002",
    ]


def test_runner_truncates_candidates_to_top_n(tmp_path: Path) -> None:
    securities = tuple(make_security(f"60000{index}") for index in range(1, 4))
    provider = FakeMarketDataProvider(
        securities,
        {security.security_id.code: make_bars(security) for security in securities},
    )

    summary = make_runner(provider, make_repository()).run(make_config(tmp_path, top_n=2))

    assert summary.passed == 3
    assert len(summary.candidates) == 2


def test_runner_uses_repository_write_and_read(tmp_path: Path) -> None:
    security = make_security("600001")
    repository = make_repository()
    provider = FakeMarketDataProvider((security,), {security.security_id.code: make_bars(security)})

    summary = make_runner(provider, repository).run(make_config(tmp_path))

    stored = repository.find(security.security_id, START_DATE, END_DATE)
    assert stored
    assert summary.candidates[0].latest_trade_date == stored[-1].trade_date


def test_runner_uses_effective_date_range_once_per_security(tmp_path: Path) -> None:
    security = make_security("600001")
    provider = FakeMarketDataProvider((security,), {security.security_id.code: make_bars(security)})

    make_runner(provider, make_repository()).run(make_config(tmp_path, history_days=10))

    assert provider.daily_calls == [
        ("600001", date(2026, 3, 22), END_DATE, Adjustment.NONE),
    ]


def test_runner_limits_number_of_scanned_securities(tmp_path: Path) -> None:
    securities = tuple(make_security(f"60000{index}") for index in range(1, 4))
    provider = FakeMarketDataProvider(
        securities,
        {security.security_id.code: make_bars(security) for security in securities},
    )

    summary = make_runner(provider, make_repository()).run(make_config(tmp_path, security_limit=2))

    assert summary.total_securities == 3
    assert summary.processed == 2
    assert [call[0] for call in provider.daily_calls] == ["600001", "600002"]


def test_runner_supports_parallel_workers(tmp_path: Path) -> None:
    securities = tuple(make_security(f"60000{index}") for index in range(1, 4))
    provider = FakeMarketDataProvider(
        securities,
        {security.security_id.code: make_bars(security) for security in securities},
    )
    connection = sqlite3.connect(":memory:", check_same_thread=False)
    SqliteSchemaInitializer().initialize(connection)

    summary = make_runner(provider, SqliteDailyBarRepository(connection)).run(
        make_config(tmp_path, workers=2)
    )

    assert summary.processed == 3
    assert summary.failed == 0
    assert len(summary.candidates) == 3


def test_runner_uses_batch_daily_bars_when_provider_supports_it(tmp_path: Path) -> None:
    securities = tuple(make_security(f"60000{index}") for index in range(1, 5))
    provider = FakeBatchMarketDataProvider(
        securities,
        {security.security_id.code: make_bars(security) for security in securities},
    )

    summary = make_runner(provider, make_repository()).run(
        make_config(tmp_path, workers=2, batch_size=2)
    )

    assert summary.processed == 4
    assert summary.failed == 0
    assert provider.daily_calls == []
    assert [call[0] for call in provider.batch_calls] == [
        ("600001", "600002"),
        ("600003", "600004"),
    ]


def test_runner_splits_failed_batches(tmp_path: Path) -> None:
    securities = tuple(make_security(f"60000{index}") for index in range(1, 5))
    provider = SplittingBatchMarketDataProvider(
        securities,
        {security.security_id.code: make_bars(security) for security in securities},
    )

    summary = make_runner(provider, make_repository()).run(
        make_config(tmp_path, workers=2, batch_size=4)
    )

    assert summary.processed == 4
    assert summary.failed == 0
    assert [call[0] for call in provider.batch_calls] == [
        ("600001", "600002"),
        ("600003", "600004"),
    ]


def test_runner_reports_progress(tmp_path: Path) -> None:
    security = make_security("600001")
    provider = FakeMarketDataProvider((security,), {security.security_id.code: make_bars(security)})
    progress: list[tuple[int, int, str]] = []
    runner = MarketScreeningRunner(
        market_data_provider=provider,
        daily_bar_repository=make_repository(),
        screening_engine=default_screening_engine(),
        indicators=default_indicators(),
        now_provider=lambda: OBSERVED_AT,
        progress_callback=lambda completed, total, security_id: progress.append(
            (completed, total, security_id)
        ),
    )

    runner.run(make_config(tmp_path))

    assert progress == [(1, 1, "600001.SH")]


def test_runner_does_not_modify_provider_input_bars(tmp_path: Path) -> None:
    security = make_security("600001")
    bars = make_bars(security)
    original = deepcopy(bars)
    provider = FakeMarketDataProvider((security,), {security.security_id.code: bars})

    make_runner(provider, make_repository()).run(make_config(tmp_path))

    assert bars == original


def test_runner_rejects_naive_now_provider(tmp_path: Path) -> None:
    security = make_security("600001")
    provider = FakeMarketDataProvider((security,), {security.security_id.code: make_bars(security)})

    with pytest.raises(ValueError, match="timezone-aware"):
        make_runner(provider, make_repository(), now=datetime(2026, 8, 7)).run(
            make_config(tmp_path)
        )


def test_runner_rejects_duplicate_indicator_names() -> None:
    provider = FakeMarketDataProvider((), {})

    with pytest.raises(ValueError, match="unique"):
        MarketScreeningRunner(
            provider,
            make_repository(),
            default_screening_engine(),
            (("SMA5", SimpleMovingAverage(5)), ("SMA5", SimpleMovingAverage(5))),
            lambda: OBSERVED_AT,
        )


def test_global_list_securities_failure_is_raised(tmp_path: Path) -> None:
    class FailingProvider(FakeMarketDataProvider):
        def list_securities(self) -> tuple[Security, ...]:
            raise RuntimeError("global unavailable")

    with pytest.raises(RuntimeError, match="global unavailable"):
        make_runner(FailingProvider((), {}), make_repository()).run(make_config(tmp_path))


def test_write_candidates_csv_fields_and_order(tmp_path: Path) -> None:
    security = make_security("600001", name="Candidate")
    rule_results = (
        RuleResult("passed_rule", True, Decimal("100"), "passed"),
        RuleResult("failed_rule", False, Decimal("0"), "failed"),
    )
    candidate = MarketCandidate(
        security=security,
        screening_result=ScreeningResult(security.security_id, True, Decimal("50"), rule_results),
        latest_close=Decimal("12.30"),
        latest_trade_date=END_DATE,
    )
    output_path = tmp_path / "nested" / "screening.csv"

    write_candidates_csv(output_path, (candidate,))

    rows = read_csv_rows(output_path)
    assert list(rows[0].keys()) == [
        "排名",
        "市场",
        "代码",
        "名称",
        "综合分",
        "最新收盘价",
        "最新交易日",
        "通过规则",
        "未通过规则",
    ]
    assert rows[0]["最新收盘价"] == "12.30"
    assert rows[0]["通过规则"] == "passed_rule"
    assert rows[0]["未通过规则"] == "failed_rule"


def test_write_candidates_csv_uses_utf8_bom(tmp_path: Path) -> None:
    output_path = tmp_path / "screening.csv"

    write_candidates_csv(output_path, ())

    assert output_path.read_bytes().startswith(b"\xef\xbb\xbf")


def test_write_candidates_csv_creates_output_directory(tmp_path: Path) -> None:
    output_path = tmp_path / "missing" / "screening.csv"

    write_candidates_csv(output_path, ())

    assert output_path.exists()
