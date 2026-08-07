"""CLI for full-market screening."""

import argparse
import sqlite3
import sys
from collections.abc import Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

from ai_invest_assistant.adapters.akshare import AkshareMarketDataProvider
from ai_invest_assistant.adapters.sqlite import SqliteDailyBarRepository, SqliteSchemaInitializer
from ai_invest_assistant.adapters.tdxquant import TdxQuantClient, TdxQuantMarketDataProvider
from ai_invest_assistant.application.market_screening import (
    MarketScreeningConfig,
    MarketScreeningRunner,
    default_indicators,
    default_screening_engine,
)
from ai_invest_assistant.domain import (
    Adjustment,
    Currency,
    DailyBar,
    Market,
    MarketSnapshot,
    Security,
    SecurityId,
)
from ai_invest_assistant.ports import MarketDataProvider


def main(argv: Sequence[str] | None = None) -> int:
    """Run market screening from CLI arguments."""
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
        config = _config_from_args(args)
        fixed_securities = _parse_symbols(args.symbols) if args.symbols is not None else None
    except SystemExit:
        return 2
    except ValueError as exc:
        print(f"parameter error: {exc}", file=sys.stderr)
        return 2

    try:
        database_path = Path(args.database)
        database_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(database_path, check_same_thread=False)) as connection:
            SqliteSchemaInitializer().initialize(connection)
            market_data_provider = _create_market_data_provider(args, fixed_securities)
            runner = MarketScreeningRunner(
                market_data_provider=market_data_provider,
                daily_bar_repository=SqliteDailyBarRepository(connection),
                screening_engine=default_screening_engine(),
                indicators=default_indicators(),
                now_provider=lambda: datetime.now(UTC),
                progress_callback=_print_progress,
            )
            summary = runner.run(config)
    except Exception as exc:
        print(f"screening failed: {exc}", file=sys.stderr)
        return 1

    print()
    print(
        "筛选完成："
        f"证券总数={summary.total_securities} 已处理={summary.processed} "
        f"候选={summary.passed} 跳过={summary.skipped} 失败={summary.failed} "
        f"输出={config.output_path}"
    )
    for skip in summary.skips[:10]:
        print(
            f"跳过明细：证券={skip.security_id} 阶段={skip.stage} 原因={skip.message}",
            file=sys.stderr,
        )
    for error in summary.errors[:10]:
        print(
            f"失败明细：证券={error.security_id} 阶段={error.stage} 原因={error.message}",
            file=sys.stderr,
        )
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ai-invest-screen")
    parser.add_argument("--start-date", default=None)
    parser.add_argument("--end-date", default=None)
    parser.add_argument("--history-days", type=int, default=260)
    parser.add_argument("--top-n", type=int, default=20)
    parser.add_argument("--minimum-score", default="75")
    parser.add_argument("--adjustment", choices=["NONE", "FORWARD", "BACKWARD"], default="NONE")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--symbols", default=None)
    parser.add_argument(
        "--market-data-source",
        choices=["akshare", "tdxquant"],
        default="akshare",
    )
    parser.add_argument("--tdx-install-path", default=None)
    parser.add_argument(
        "--tdx-amount-unit",
        choices=["wan", "yuan"],
        default="wan",
        help="TdxQuant Amount unit: wan means ten-thousand CNY, yuan means CNY.",
    )
    parser.add_argument("--tdx-batch-size", type=int, default=100)
    parser.add_argument("--output", required=True)
    parser.add_argument("--database", default="output/market_data.sqlite")
    return parser


def _config_from_args(args: argparse.Namespace) -> MarketScreeningConfig:
    end_date = _parse_date(args.end_date) if args.end_date is not None else date.today()
    start_date = (
        _parse_date(args.start_date)
        if args.start_date is not None
        else _default_start_date(end_date, args.history_days)
    )
    return MarketScreeningConfig(
        start_date=start_date,
        end_date=end_date,
        history_days=args.history_days,
        top_n=args.top_n,
        minimum_score=_parse_decimal(args.minimum_score),
        adjustment=Adjustment(args.adjustment),
        output_path=Path(args.output),
        security_limit=args.limit,
        workers=args.workers,
        batch_size=args.tdx_batch_size if args.market_data_source == "tdxquant" else 1,
    )


def _parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"invalid date: {value}") from exc


def _parse_decimal(value: str) -> Decimal:
    try:
        return Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"invalid decimal: {value}") from exc


def _create_market_data_provider(
    args: argparse.Namespace,
    fixed_securities: tuple[Security, ...] | None,
) -> MarketDataProvider:
    if args.market_data_source == "akshare":
        akshare_provider: MarketDataProvider = AkshareMarketDataProvider()
        if fixed_securities is None:
            return akshare_provider
        return FixedSecurityMarketDataProvider(akshare_provider, fixed_securities)
    if args.market_data_source == "tdxquant":
        securities = fixed_securities
        if securities is None:
            securities = AkshareMarketDataProvider().list_securities()
        return TdxQuantMarketDataProvider(
            client=TdxQuantClient(
                tdx_install_path=Path(args.tdx_install_path)
                if args.tdx_install_path is not None
                else None
            ),
            securities=securities,
            amount_multiplier=_tdx_amount_multiplier(args.tdx_amount_unit),
        )
    raise ValueError(f"unsupported market data source: {args.market_data_source}")


def _tdx_amount_multiplier(unit: str) -> Decimal:
    if unit == "wan":
        return Decimal("10000")
    if unit == "yuan":
        return Decimal("1")
    raise ValueError(f"unsupported TdxQuant amount unit: {unit}")


def _default_start_date(end_date: date, history_days: int) -> date:
    if not isinstance(history_days, int) or isinstance(history_days, bool) or history_days <= 0:
        return end_date
    return end_date - timedelta(days=history_days - 1)


def _print_progress(completed: int, total: int, security_id: str) -> None:
    print(f"\r进度：{completed}/{total} 当前={security_id}", end="", flush=True)


def _parse_symbols(value: str) -> tuple[Security, ...]:
    securities: list[Security] = []
    for raw_symbol in value.split(","):
        symbol = raw_symbol.strip()
        if not symbol:
            raise ValueError("symbols must not contain blank items")
        securities.append(_parse_symbol(symbol))
    if not securities:
        raise ValueError("symbols must not be empty")
    return tuple(securities)


def _parse_symbol(symbol: str) -> Security:
    try:
        code, market_value = symbol.split(".", maxsplit=1)
    except ValueError as exc:
        raise ValueError(f"invalid symbol: {symbol}") from exc
    if len(code) != 6 or not code.isascii() or not code.isdigit():
        raise ValueError(f"invalid symbol code: {symbol}")
    try:
        market = Market(market_value.upper())
    except ValueError as exc:
        raise ValueError(f"invalid symbol market: {symbol}") from exc
    security_id = SecurityId(market, code)
    return Security(security_id, str(security_id), Currency.CNY)


@dataclass(frozen=True, slots=True)
class FixedSecurityMarketDataProvider:
    """Override list_securities while delegating market data calls."""

    delegate: MarketDataProvider
    securities: tuple[Security, ...]

    def list_securities(self) -> tuple[Security, ...]:
        return self.securities

    def get_daily_bars(
        self,
        security_id: SecurityId,
        start_date: date,
        end_date: date,
        adjustment: Adjustment = Adjustment.NONE,
    ) -> tuple[DailyBar, ...]:
        return self.delegate.get_daily_bars(security_id, start_date, end_date, adjustment)

    def get_market_snapshot(self, security_id: SecurityId) -> MarketSnapshot:
        return self.delegate.get_market_snapshot(security_id)


if __name__ == "__main__":
    raise SystemExit(main())
