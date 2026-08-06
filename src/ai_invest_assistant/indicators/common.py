"""Shared indicator validation helpers."""

from ai_invest_assistant.domain import DailyBar, SecurityId

SUPPORTED_MOVING_AVERAGE_WINDOWS = (5, 10, 20, 30, 60, 120, 250)


def require_valid_bars(bars: tuple[DailyBar, ...]) -> SecurityId:
    """Validate common DailyBar input requirements."""
    if not isinstance(bars, tuple):
        raise ValueError("bars must be a tuple")
    if not bars:
        raise ValueError("bars must not be empty")

    security_id = bars[0].security_id
    previous_date = bars[0].trade_date
    seen_dates = {previous_date}

    for index, bar in enumerate(bars):
        if bar.security_id != security_id:
            raise ValueError("all bars must have the same security_id")
        if index == 0:
            continue
        if bar.trade_date <= previous_date:
            if bar.trade_date in seen_dates:
                raise ValueError(f"duplicate trade_date: {bar.trade_date}")
            raise ValueError("bars must be sorted by trade_date ascending")
        seen_dates.add(bar.trade_date)
        previous_date = bar.trade_date

    return security_id


def require_supported_window(window: int) -> None:
    """Validate moving-average window support."""
    if not isinstance(window, int) or isinstance(window, bool):
        raise ValueError("window must be an integer")
    if window not in SUPPORTED_MOVING_AVERAGE_WINDOWS:
        raise ValueError(f"unsupported moving average window: {window}")
