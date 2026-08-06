"""Thin AKShare SDK wrapper."""

from importlib import import_module
from typing import Any

from .errors import MarketDataUnavailableError


class AkshareClient:
    """Wrap raw AKShare calls behind an injectable client."""

    def stock_a_spot(self) -> Any:
        """Return the raw A-share real-time quote DataFrame."""
        try:
            ak: Any = import_module("akshare")

            return ak.stock_zh_a_spot_em()
        except Exception as exc:
            raise MarketDataUnavailableError("AKShare A-share spot data is unavailable") from exc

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

            return ak.stock_zh_a_hist(
                symbol=symbol,
                period="daily",
                start_date=start_date,
                end_date=end_date,
                adjust=adjustment,
            )
        except Exception as exc:
            raise MarketDataUnavailableError(
                f"AKShare daily data is unavailable for {symbol}"
            ) from exc
