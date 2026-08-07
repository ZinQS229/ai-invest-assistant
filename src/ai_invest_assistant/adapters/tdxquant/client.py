"""Thin TdxQuant/tqcenter wrapper."""

import os
import sys
from contextlib import contextmanager
from importlib import import_module
from pathlib import Path
from threading import Lock
from types import ModuleType
from typing import Any

from .errors import TdxQuantUnavailableError

TQ_PATH_ENV = "AI_INVEST_TDX_PATH"


class TdxQuantClient:
    """Wrap raw TdxQuant calls behind an injectable client."""

    def __init__(
        self,
        *,
        tdx_install_path: Path | None = None,
        strategy_file: Path | None = None,
        tq_module: Any | None = None,
    ) -> None:
        self._tdx_install_path = tdx_install_path
        self._strategy_file = strategy_file if strategy_file is not None else Path(__file__)
        self._tq_module = tq_module
        self._initialized = tq_module is not None
        self._lock = Lock()

    def get_market_data(
        self,
        *,
        stock_list: list[str],
        start_time: str,
        end_time: str,
        period: str,
        count: int,
        dividend_type: str,
        field_list: list[str],
        fill_data: bool,
    ) -> Any:
        """Return raw TdxQuant market data."""
        with self._lock:
            try:
                tq = self._load_tq()
                return tq.get_market_data(
                    stock_list=stock_list,
                    start_time=start_time,
                    end_time=end_time,
                    period=period,
                    count=count,
                    dividend_type=dividend_type,
                    field_list=field_list,
                    fill_data=fill_data,
                )
            except Exception as exc:
                raise TdxQuantUnavailableError(
                    f"TdxQuant market data is unavailable: {exc}"
                ) from exc

    def get_market_snapshot(self, *, stock_code: str) -> Any:
        """Return raw TdxQuant market snapshot data."""
        with self._lock:
            try:
                tq = self._load_tq()
                return tq.get_market_snapshot(stock_code=stock_code)
            except Exception as exc:
                raise TdxQuantUnavailableError(
                    f"TdxQuant market snapshot is unavailable for {stock_code}: {exc}"
                ) from exc

    def _load_tq(self) -> Any:
        if self._tq_module is None:
            install_path = self._resolve_install_path()
            pyplugins_user_path = install_path / "PYPlugins" / "user"
            if not pyplugins_user_path.exists():
                raise TdxQuantUnavailableError(
                    f"TdxQuant PYPlugins/user path does not exist: {pyplugins_user_path}"
                )
            path_text = str(pyplugins_user_path)
            if path_text not in sys.path:
                sys.path.insert(0, path_text)
            with _temporary_cwd(install_path):
                module = import_module("tqcenter")
            self._tq_module = _module_tq(module)
        if not self._initialized:
            with _temporary_cwd(self._resolve_install_path(required=False)):
                self._tq_module.initialize(str(self._strategy_file))
            self._initialized = True
        return self._tq_module

    def _resolve_install_path(self, *, required: bool = True) -> Path:
        if self._tdx_install_path is not None:
            return self._tdx_install_path
        env_value = os.environ.get(TQ_PATH_ENV)
        if env_value:
            return Path(env_value)
        if required:
            raise TdxQuantUnavailableError(
                f"TdxQuant install path is required; pass --tdx-install-path or set {TQ_PATH_ENV}"
            )
        return Path.cwd()


def _module_tq(module: ModuleType) -> Any:
    try:
        return module.tq
    except AttributeError as exc:
        raise TdxQuantUnavailableError("tqcenter module does not expose tq") from exc


@contextmanager
def _temporary_cwd(path: Path) -> Any:
    previous = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(previous)
