"""Tests for market screening CLI."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from ai_invest_assistant.cli import screen_market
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

OBSERVED_AT = datetime(2026, 8, 7, 10, 30, tzinfo=UTC)


class FakeCliProvider:
    def __init__(self) -> None:
        self.security = Security(SecurityId(Market.SHANGHAI, "600001"), "CLI", Currency.CNY)

    def list_securities(self) -> tuple[Security, ...]:
        return (self.security,)

    def get_daily_bars(
        self,
        security_id: SecurityId,
        start_date: date,
        end_date: date,
        adjustment: Adjustment = Adjustment.NONE,
    ) -> tuple[DailyBar, ...]:
        bars: list[DailyBar] = []
        current_date = start_date
        index = 0
        while current_date <= end_date:
            close = Decimal("10") + Decimal(index)
            bars.append(
                DailyBar(
                    security_id=security_id,
                    trade_date=current_date,
                    open=close,
                    high=close,
                    low=close,
                    close=close,
                    previous_close=None,
                    volume=1000 + index,
                    turnover=Decimal("600000000"),
                    adjustment=adjustment,
                    source=DataSource.AKSHARE,
                    observed_at=OBSERVED_AT,
                )
            )
            current_date += timedelta(days=1)
            index += 1
        return tuple(bars)

    def get_market_snapshot(self, security_id: SecurityId) -> MarketSnapshot:
        raise NotImplementedError("not used by CLI tests")


class FailingCliProvider(FakeCliProvider):
    def list_securities(self) -> tuple[Security, ...]:
        raise RuntimeError("provider failed")


class FakeTdxCliProvider(FakeCliProvider):
    created_with: dict[str, object] = {}

    def __init__(self, **kwargs: object) -> None:
        super().__init__()
        self.created_with = kwargs
        FakeTdxCliProvider.created_with = kwargs


class FakeTdxClient:
    def __init__(self, **kwargs: object) -> None:
        self.kwargs = kwargs


def test_cli_returns_parameter_error_for_invalid_date(tmp_path: Path) -> None:
    exit_code = screen_market.main(
        [
            "--start-date",
            "bad-date",
            "--output",
            str(tmp_path / "screening.csv"),
        ]
    )

    assert exit_code == 2


def test_cli_success_exit_code(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(screen_market, "AkshareMarketDataProvider", FakeCliProvider)

    exit_code = screen_market.main(
        [
            "--start-date",
            "2026-01-01",
            "--end-date",
            "2026-03-31",
            "--history-days",
            "90",
            "--top-n",
            "20",
            "--output",
            str(tmp_path / "screening.csv"),
            "--database",
            str(tmp_path / "market_data.sqlite"),
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "筛选完成" in captured.out
    assert tmp_path.joinpath("screening.csv").exists()


def test_cli_accepts_limit_argument(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(screen_market, "AkshareMarketDataProvider", FakeCliProvider)

    exit_code = screen_market.main(
        [
            "--start-date",
            "2026-01-01",
            "--end-date",
            "2026-03-31",
            "--limit",
            "1",
            "--output",
            str(tmp_path / "screening.csv"),
            "--database",
            str(tmp_path / "market_data.sqlite"),
        ]
    )

    assert exit_code == 0


def test_cli_accepts_workers_argument(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(screen_market, "AkshareMarketDataProvider", FakeCliProvider)

    exit_code = screen_market.main(
        [
            "--start-date",
            "2026-01-01",
            "--end-date",
            "2026-03-31",
            "--workers",
            "2",
            "--output",
            str(tmp_path / "screening.csv"),
            "--database",
            str(tmp_path / "market_data.sqlite"),
        ]
    )

    assert exit_code == 0


def test_cli_accepts_tdxquant_market_data_source(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(screen_market, "TdxQuantClient", FakeTdxClient)
    monkeypatch.setattr(screen_market, "TdxQuantMarketDataProvider", FakeTdxCliProvider)

    exit_code = screen_market.main(
        [
            "--start-date",
            "2026-01-01",
            "--end-date",
            "2026-03-31",
            "--market-data-source",
            "tdxquant",
            "--symbols",
            "600001.SH",
            "--tdx-install-path",
            "D:\\new_tdx",
            "--tdx-amount-unit",
            "yuan",
            "--tdx-batch-size",
            "50",
            "--output",
            str(tmp_path / "screening.csv"),
            "--database",
            str(tmp_path / "market_data.sqlite"),
        ]
    )

    assert exit_code == 0
    assert FakeTdxCliProvider.created_with["amount_multiplier"] == Decimal("1")


def test_cli_uses_tdx_batch_size_only_for_tdxquant(tmp_path: Path) -> None:
    tdx_args = screen_market._build_parser().parse_args(
        [
            "--market-data-source",
            "tdxquant",
            "--tdx-batch-size",
            "50",
            "--output",
            str(tmp_path / "tdx.csv"),
        ]
    )
    akshare_args = screen_market._build_parser().parse_args(
        [
            "--market-data-source",
            "akshare",
            "--tdx-batch-size",
            "50",
            "--output",
            str(tmp_path / "akshare.csv"),
        ]
    )

    assert screen_market._config_from_args(tdx_args).batch_size == 50
    assert screen_market._config_from_args(akshare_args).batch_size == 1


def test_cli_defaults_start_date_from_history_days(tmp_path: Path) -> None:
    args = screen_market._build_parser().parse_args(
        [
            "--end-date",
            "2026-08-07",
            "--history-days",
            "260",
            "--output",
            str(tmp_path / "screening.csv"),
        ]
    )

    config = screen_market._config_from_args(args)

    assert config.start_date == date(2026, 8, 7) - timedelta(days=259)
    assert config.end_date == date(2026, 8, 7)


def test_cli_symbols_bypass_security_list(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(screen_market, "AkshareMarketDataProvider", FailingCliProvider)

    exit_code = screen_market.main(
        [
            "--start-date",
            "2026-01-01",
            "--end-date",
            "2026-03-31",
            "--symbols",
            "600001.SH",
            "--output",
            str(tmp_path / "screening.csv"),
            "--database",
            str(tmp_path / "market_data.sqlite"),
        ]
    )

    assert exit_code == 0


def test_cli_rejects_invalid_symbols(tmp_path: Path) -> None:
    exit_code = screen_market.main(
        [
            "--symbols",
            "bad-symbol",
            "--output",
            str(tmp_path / "screening.csv"),
        ]
    )

    assert exit_code == 2


def test_cli_global_failure_exit_code(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(screen_market, "AkshareMarketDataProvider", FailingCliProvider)

    exit_code = screen_market.main(
        [
            "--start-date",
            "2026-01-01",
            "--end-date",
            "2026-03-31",
            "--output",
            str(tmp_path / "screening.csv"),
            "--database",
            str(tmp_path / "market_data.sqlite"),
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "screening failed" in captured.err
