"""Full-market screening application runner."""

import csv
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from threading import Lock
from typing import TypeVar

from ai_invest_assistant.domain import Adjustment, DailyBar, Security
from ai_invest_assistant.indicators import (
    ExponentialMovingAverage,
    Indicator,
    IndicatorResult,
    SimpleMovingAverage,
)
from ai_invest_assistant.ports import DailyBarRepository, MarketDataProvider
from ai_invest_assistant.screening import (
    CloseAboveSmaRule,
    DistanceFromRecentHighRule,
    MinimumTurnoverRule,
    ScreeningContext,
    ScreeningEngine,
    ScreeningResult,
    SmaAlignmentRule,
)

DEFAULT_MINIMUM_TURNOVER = Decimal("500000000")
DEFAULT_RECENT_HIGH_WINDOW = 20
DEFAULT_MAXIMUM_DISTANCE_PERCENT = Decimal("5")
DEFAULT_PASS_SCORE = Decimal("75")
DEFAULT_INDICATOR_KEYS = ("SMA5", "SMA20", "SMA60", "EMA12", "EMA26")
CSV_FIELDNAMES = [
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
RULE_LABELS = {
    "minimum_turnover": "最低成交额",
    "close_above_sma": "收盘价高于均线",
    "sma_alignment": "均线多头排列",
    "distance_from_recent_high": "接近近期高点",
}
T = TypeVar("T")
ProgressCallback = Callable[[int, int, str], None]


@dataclass(frozen=True, slots=True)
class MarketScreeningConfig:
    """Immutable configuration for one market screening run."""

    start_date: date
    end_date: date
    history_days: int
    top_n: int
    minimum_score: Decimal
    adjustment: Adjustment
    output_path: Path
    security_limit: int | None = None
    workers: int = 1

    def __post_init__(self) -> None:
        if not isinstance(self.start_date, date) or isinstance(self.start_date, datetime):
            raise ValueError("start_date must be a date")
        if not isinstance(self.end_date, date) or isinstance(self.end_date, datetime):
            raise ValueError("end_date must be a date")
        if self.start_date > self.end_date:
            raise ValueError("start_date cannot be later than end_date")
        if not isinstance(self.history_days, int) or isinstance(self.history_days, bool):
            raise ValueError("history_days must be an integer")
        if self.history_days <= 0:
            raise ValueError("history_days must be greater than 0")
        if not isinstance(self.top_n, int) or isinstance(self.top_n, bool):
            raise ValueError("top_n must be an integer")
        if self.top_n <= 0:
            raise ValueError("top_n must be greater than 0")
        if not isinstance(self.minimum_score, Decimal):
            raise ValueError("minimum_score must be a Decimal")
        if (
            not self.minimum_score.is_finite()
            or self.minimum_score < Decimal("0")
            or self.minimum_score > Decimal("100")
        ):
            raise ValueError("minimum_score must be between 0 and 100")
        if not isinstance(self.adjustment, Adjustment):
            raise ValueError("adjustment must be an Adjustment")
        if not isinstance(self.output_path, Path) or not str(self.output_path):
            raise ValueError("output_path must not be empty")
        if self.security_limit is not None:
            if not isinstance(self.security_limit, int) or isinstance(self.security_limit, bool):
                raise ValueError("security_limit must be an integer")
            if self.security_limit <= 0:
                raise ValueError("security_limit must be greater than 0")
        if not isinstance(self.workers, int) or isinstance(self.workers, bool):
            raise ValueError("workers must be an integer")
        if self.workers <= 0:
            raise ValueError("workers must be greater than 0")

    @property
    def effective_start_date(self) -> date:
        """Return the later of configured start_date and history lookback start."""
        history_start = self.end_date - timedelta(days=self.history_days - 1)
        return max(self.start_date, history_start)


@dataclass(frozen=True, slots=True)
class MarketCandidate:
    """One security that passed market screening."""

    security: Security
    screening_result: ScreeningResult
    latest_close: Decimal
    latest_trade_date: date


@dataclass(frozen=True, slots=True)
class MarketScreeningError:
    """Per-security screening failure information."""

    security_id: str
    stage: str
    message: str


@dataclass(frozen=True, slots=True)
class MarketScreeningSkip:
    """Per-security screening skip information."""

    security_id: str
    stage: str
    message: str


@dataclass(frozen=True, slots=True)
class MarketScreeningSummary:
    """Summary of one full-market screening run."""

    started_at: datetime
    finished_at: datetime
    total_securities: int
    processed: int
    passed: int
    failed: int
    skipped: int
    candidates: tuple[MarketCandidate, ...]
    errors: tuple[MarketScreeningError, ...]
    skips: tuple[MarketScreeningSkip, ...]


class MarketScreeningRunner:
    """Run full-market data fetch, indicator calculation, and screening."""

    def __init__(
        self,
        market_data_provider: MarketDataProvider,
        daily_bar_repository: DailyBarRepository,
        screening_engine: ScreeningEngine,
        indicators: tuple[tuple[str, Indicator], ...],
        now_provider: Callable[[], datetime],
        progress_callback: ProgressCallback | None = None,
    ) -> None:
        if not indicators:
            raise ValueError("indicators must not be empty")
        indicator_names = [name for name, _ in indicators]
        if len(set(indicator_names)) != len(indicator_names):
            raise ValueError("indicator names must be unique")
        for name in indicator_names:
            if not isinstance(name, str) or not name.strip():
                raise ValueError("indicator names must not be blank")
        self._market_data_provider = market_data_provider
        self._daily_bar_repository = daily_bar_repository
        self._screening_engine = screening_engine
        self._indicators = indicators
        self._now_provider = now_provider
        self._progress_callback = progress_callback
        self._repository_lock = Lock()

    def run(self, config: MarketScreeningConfig) -> MarketScreeningSummary:
        """Run screening and write CSV output."""
        started_at = _aware_now(self._now_provider)
        securities = self._market_data_provider.list_securities()
        securities_to_process = (
            securities[: config.security_limit] if config.security_limit is not None else securities
        )
        candidates: list[MarketCandidate] = []
        errors: list[MarketScreeningError] = []
        skips: list[MarketScreeningSkip] = []
        outcomes = self._process_securities(securities_to_process, config)
        for outcome in outcomes:
            if outcome.error is not None:
                errors.append(outcome.error)
                continue
            if outcome.skip is not None:
                skips.append(outcome.skip)
                continue
            if outcome.candidate is not None:
                candidates.append(outcome.candidate)
        processed = len(outcomes) - len(errors) - len(skips)

        passed_count = len(candidates)
        sorted_candidates = tuple(
            sorted(
                candidates,
                key=lambda candidate: (
                    -candidate.screening_result.total_score,
                    str(candidate.security.security_id),
                ),
            )[: config.top_n]
        )
        write_candidates_csv(config.output_path, sorted_candidates)
        finished_at = _aware_now(self._now_provider)
        return MarketScreeningSummary(
            started_at=started_at,
            finished_at=finished_at,
            total_securities=len(securities),
            processed=processed,
            passed=passed_count,
            failed=len(errors),
            skipped=len(skips),
            candidates=sorted_candidates,
            errors=tuple(errors),
            skips=tuple(skips),
        )

    def _process_securities(
        self,
        securities: tuple[Security, ...],
        config: MarketScreeningConfig,
    ) -> tuple["_SecurityOutcome", ...]:
        if config.workers == 1:
            return tuple(
                self._process_security_outcome(security, config, index, len(securities))
                for index, security in enumerate(securities, start=1)
            )
        outcomes: list[_SecurityOutcome] = []
        completed = 0
        with ThreadPoolExecutor(max_workers=config.workers) as executor:
            futures = [
                executor.submit(self._process_security_outcome, security, config, None, None)
                for security in securities
            ]
            for future in as_completed(futures):
                completed += 1
                outcome = future.result()
                outcomes.append(outcome)
                self._emit_progress(completed, len(securities), outcome.security_id)
        return tuple(outcomes)

    def _process_security_outcome(
        self,
        security: Security,
        config: MarketScreeningConfig,
        completed: int | None,
        total: int | None,
    ) -> "_SecurityOutcome":
        try:
            candidate = self._process_security(security, config)
        except _SecuritySkipped as exc:
            outcome = _SecurityOutcome(
                security_id=str(security.security_id),
                candidate=None,
                error=None,
                skip=MarketScreeningSkip(
                    security_id=str(security.security_id),
                    stage=exc.stage,
                    message=exc.message,
                ),
            )
        except _SecurityProcessingError as exc:
            outcome = _SecurityOutcome(
                security_id=str(security.security_id),
                candidate=None,
                error=MarketScreeningError(
                    security_id=str(security.security_id),
                    stage=exc.stage,
                    message=exc.message,
                ),
                skip=None,
            )
        except Exception as exc:
            outcome = _SecurityOutcome(
                security_id=str(security.security_id),
                candidate=None,
                error=MarketScreeningError(
                    security_id=str(security.security_id),
                    stage="security",
                    message=str(exc),
                ),
                skip=None,
            )
        else:
            outcome = _SecurityOutcome(
                security_id=str(security.security_id),
                candidate=candidate,
                error=None,
                skip=None,
            )
        if completed is not None and total is not None:
            self._emit_progress(completed, total, outcome.security_id)
        return outcome

    def _process_security(
        self,
        security: Security,
        config: MarketScreeningConfig,
    ) -> MarketCandidate | None:
        bars = _run_security_stage(
            "fetch_daily_bars",
            lambda: self._market_data_provider.get_daily_bars(
                security.security_id,
                config.effective_start_date,
                config.end_date,
                config.adjustment,
            ),
        )
        if not bars:
            raise _SecuritySkipped(
                stage="fetch_daily_bars",
                message="no daily bars returned by market data provider",
            )
        with self._repository_lock:
            _run_security_stage("save_bars", lambda: self._daily_bar_repository.save(bars))
            stored_bars = _run_security_stage(
                "load_bars",
                lambda: self._daily_bar_repository.find(
                    security.security_id,
                    config.effective_start_date,
                    config.end_date,
                ),
            )
        if not stored_bars:
            raise _SecuritySkipped(
                stage="load_bars",
                message="no daily bars available after repository read",
            )
        indicator_results = _run_security_stage(
            "calculate_indicators",
            lambda: _calculate_indicators(self._indicators, stored_bars),
        )
        screening_result = _run_security_stage(
            "screen",
            lambda: self._screening_engine.evaluate(
                ScreeningContext(
                    security=security,
                    bars=stored_bars,
                    indicators=indicator_results,
                )
            ),
        )
        if screening_result.total_score < config.minimum_score:
            return None
        latest_bar = stored_bars[-1]
        return MarketCandidate(
            security=security,
            screening_result=screening_result,
            latest_close=latest_bar.close,
            latest_trade_date=latest_bar.trade_date,
        )

    def _emit_progress(self, completed: int, total: int, security_id: str) -> None:
        if self._progress_callback is not None:
            self._progress_callback(completed, total, security_id)


def default_indicators() -> tuple[tuple[str, Indicator], ...]:
    """Return the fixed M5.5 indicator set."""
    return (
        ("SMA5", SimpleMovingAverage(5)),
        ("SMA20", SimpleMovingAverage(20)),
        ("SMA60", SimpleMovingAverage(60)),
        ("EMA12", ExponentialMovingAverage(12)),
        ("EMA26", ExponentialMovingAverage(26)),
    )


def default_screening_engine() -> ScreeningEngine:
    """Return the fixed M5.5 screening rule composition."""
    return ScreeningEngine(
        rules=(
            MinimumTurnoverRule(DEFAULT_MINIMUM_TURNOVER),
            CloseAboveSmaRule("SMA20"),
            SmaAlignmentRule(("SMA5", "SMA20", "SMA60")),
            DistanceFromRecentHighRule(
                DEFAULT_RECENT_HIGH_WINDOW,
                DEFAULT_MAXIMUM_DISTANCE_PERCENT,
            ),
        ),
        pass_score=DEFAULT_PASS_SCORE,
    )


def write_candidates_csv(output_path: Path, candidates: tuple[MarketCandidate, ...]) -> None:
    """Write candidates as UTF-8 with BOM CSV for Excel compatibility."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=CSV_FIELDNAMES,
        )
        writer.writeheader()
        for rank, candidate in enumerate(candidates, start=1):
            rule_results = candidate.screening_result.rule_results
            writer.writerow(
                {
                    "排名": str(rank),
                    "市场": candidate.security.security_id.market.value,
                    "代码": candidate.security.security_id.code,
                    "名称": candidate.security.name,
                    "综合分": str(candidate.screening_result.total_score),
                    "最新收盘价": str(candidate.latest_close),
                    "最新交易日": candidate.latest_trade_date.isoformat(),
                    "通过规则": "|".join(
                        _rule_label(result.rule_name) for result in rule_results if result.passed
                    ),
                    "未通过规则": "|".join(
                        _rule_label(result.rule_name)
                        for result in rule_results
                        if not result.passed
                    ),
                }
            )


def _calculate_indicators(
    indicators: tuple[tuple[str, Indicator], ...],
    bars: tuple[DailyBar, ...],
) -> dict[str, IndicatorResult]:
    return {name: indicator.calculate(bars) for name, indicator in indicators}


@dataclass(frozen=True, slots=True)
class _SecurityProcessingError(Exception):
    stage: str
    message: str


@dataclass(frozen=True, slots=True)
class _SecuritySkipped(Exception):
    stage: str
    message: str


@dataclass(frozen=True, slots=True)
class _SecurityOutcome:
    security_id: str
    candidate: MarketCandidate | None
    error: MarketScreeningError | None
    skip: MarketScreeningSkip | None


def _run_security_stage(stage: str, action: Callable[[], T]) -> T:
    try:
        return action()
    except Exception as exc:
        raise _SecurityProcessingError(stage=stage, message=str(exc)) from exc


def _aware_now(now_provider: Callable[[], datetime]) -> datetime:
    value = now_provider()
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("now_provider must return a timezone-aware datetime")
    return value.astimezone(UTC)


def _rule_label(rule_name: str) -> str:
    return RULE_LABELS.get(rule_name, rule_name)
