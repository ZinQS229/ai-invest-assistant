"""Thin AKShare SDK wrapper."""

import os
from collections.abc import Callable
from importlib import import_module
from typing import Any

from .errors import MarketDataUnavailableError
from .mapper import (
    FIELD_CLOSE,
    FIELD_CODE,
    FIELD_DATE,
    FIELD_HIGH,
    FIELD_LOW,
    FIELD_NAME,
    FIELD_OPEN,
    FIELD_TURNOVER,
    FIELD_VOLUME,
)

_TQDM_DISABLED = False


class AkshareClient:
    """Wrap raw AKShare calls behind an injectable client."""

    def stock_a_spot(self) -> Any:
        """Return the raw A-share quote/list DataFrame."""
        try:
            ak: Any = import_module("akshare")
            return _call_quietly(ak.stock_zh_a_spot_em)
        except Exception:
            try:
                ak = import_module("akshare")
                return _normalize_code_name_frame(_call_quietly(ak.stock_info_a_code_name))
            except Exception as fallback_exc:
                raise MarketDataUnavailableError(
                    "AKShare A-share spot data is unavailable"
                ) from fallback_exc

    def stock_a_daily(
        self,
        *,
        symbol: str,
        start_date: str,
        end_date: str,
        adjustment: str,
    ) -> Any:
        """Return the raw historical daily bars DataFrame."""
        try:
            ak: Any = import_module("akshare")
            return _call_quietly(
                ak.stock_zh_a_hist,
                symbol=symbol,
                period="daily",
                start_date=start_date,
                end_date=end_date,
                adjust=adjustment,
            )
        except Exception:
            try:
                ak = import_module("akshare")
                return _normalize_tx_daily_frame(
                    _call_quietly(
                        ak.stock_zh_a_hist_tx,
                        symbol=_tx_symbol(symbol),
                        start_date=start_date,
                        end_date=end_date,
                        adjust=adjustment,
                    )
                )
            except Exception as fallback_exc:
                raise MarketDataUnavailableError(
                    f"AKShare daily data is unavailable for {symbol}"
                ) from fallback_exc


def _tx_symbol(symbol: str) -> str:
    if symbol.startswith("6"):
        return f"sh{symbol}"
    return f"sz{symbol}"


def _normalize_tx_daily_frame(frame: Any) -> Any:
    return frame.rename(
        columns={
            "date": FIELD_DATE,
            "open": FIELD_OPEN,
            "high": FIELD_HIGH,
            "low": FIELD_LOW,
            "close": FIELD_CLOSE,
            "volume": FIELD_VOLUME,
            "amount": FIELD_TURNOVER,
        }
    )


def _normalize_code_name_frame(frame: Any) -> Any:
    return frame.rename(columns={"code": FIELD_CODE, "name": FIELD_NAME})


def _call_quietly(func: Callable[..., Any], *args: object, **kwargs: object) -> Any:
    os.environ.setdefault("TQDM_DISABLE", "1")
    _disable_tqdm_output()
    return func(*args, **kwargs)


def _disable_tqdm_output() -> None:
    global _TQDM_DISABLED
    if _TQDM_DISABLED:
        return
    for module_name in ("tqdm", "tqdm.auto", "tqdm.std", "tqdm.notebook"):
        try:
            module = import_module(module_name)
        except Exception:
            continue
        original_tqdm = getattr(module, "tqdm", None)
        if original_tqdm is None:
            continue

        def silent_tqdm(
            *args: object, _original_tqdm: Any = original_tqdm, **kwargs: object
        ) -> Any:
            kwargs["disable"] = True
            return _original_tqdm(*args, **kwargs)

        tqdm_module: Any = module
        tqdm_module.tqdm = silent_tqdm
    _TQDM_DISABLED = True
