"""Map TdxQuant rows to domain objects."""

from collections.abc import Mapping
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from math import isnan
from typing import Any

from ai_invest_assistant.domain import (
    Adjustment,
    DailyBar,
    DataSource,
    DomainError,
    MarketSnapshot,
    SecurityId,
)

from .errors import TdxQuantMappingError

FIELD_OPEN = "Open"
FIELD_HIGH = "High"
FIELD_LOW = "Low"
FIELD_CLOSE = "Close"
FIELD_VOLUME = "Volume"
FIELD_AMOUNT = "Amount"
FIELD_LAST_PRICE_CANDIDATES = (
    "Now",
    "LastPrice",
    "Price",
    "Close",
    "now",
    "last_price",
    "price",
    "close",
)
FIELD_PREVIOUS_CLOSE_CANDIDATES = ("LastClose", "PreClose", "previous_close", "last_close")
FIELD_CHANGE_PERCENT_CANDIDATES = (
    "ChangePercent",
    "ChangeRatio",
    "ZAF",
    "ZDF",
    "change_percent",
    "changeRatio",
)
FIELD_VOLUME_CANDIDATES = ("Volume", "volume")
FIELD_AMOUNT_CANDIDATES = ("Amount", "amount", "Turnover", "turnover")

_ADJUSTMENT_MAP = {
    Adjustment.NONE: "none",
    Adjustment.FORWARD: "front",
    Adjustment.BACKWARD: "back",
}
_MISSING_STRINGS = {"", "--", "nan", "none", "null", "NaT"}


def adjustment_to_tdxquant(adjustment: Adjustment) -> str:
    """Map domain adjustment to TdxQuant dividend_type."""
    try:
        return _ADJUSTMENT_MAP[adjustment]
    except KeyError as exc:
        raise TdxQuantMappingError("unsupported adjustment value") from exc


def security_id_to_tdx_symbol(security_id: SecurityId) -> str:
    """Return TdxQuant stock code format, e.g. 600519.SH."""
    return str(security_id)


def map_daily_bars(
    raw_data: Mapping[str, Any],
    *,
    security_id: SecurityId,
    adjustment: Adjustment,
    observed_at: datetime,
    amount_multiplier: Decimal,
) -> tuple[DailyBar, ...]:
    """Map TdxQuant get_market_data output to DailyBar objects."""
    _require_fields(raw_data, (FIELD_OPEN, FIELD_HIGH, FIELD_LOW, FIELD_CLOSE, FIELD_VOLUME))
    symbol = security_id_to_tdx_symbol(security_id)
    rows_by_date: dict[date, dict[str, Any]] = {}
    for field_name in (FIELD_OPEN, FIELD_HIGH, FIELD_LOW, FIELD_CLOSE, FIELD_VOLUME, FIELD_AMOUNT):
        if field_name not in raw_data:
            continue
        for raw_trade_date, value in _field_items(raw_data[field_name], symbol):
            trade_date = _to_date(raw_trade_date)
            rows_by_date.setdefault(trade_date, {})[field_name] = value
    bars: list[DailyBar] = []
    previous_close: Decimal | None = None
    for trade_date in sorted(rows_by_date):
        row = rows_by_date[trade_date]
        try:
            close = _required_decimal(row, FIELD_CLOSE)
            bar = DailyBar(
                security_id=security_id,
                trade_date=trade_date,
                open=_required_decimal(row, FIELD_OPEN),
                high=_required_decimal(row, FIELD_HIGH),
                low=_required_decimal(row, FIELD_LOW),
                close=close,
                previous_close=previous_close,
                volume=_required_int(row, FIELD_VOLUME),
                turnover=_optional_decimal(row, FIELD_AMOUNT, Decimal("0")) * amount_multiplier,
                adjustment=adjustment,
                source=DataSource.TDXQUANT,
                observed_at=observed_at,
            )
        except DomainError as exc:
            raise TdxQuantMappingError("TdxQuant daily bar violates domain invariants") from exc
        bars.append(bar)
        previous_close = close
    return tuple(bars)


def map_daily_bars_by_security(
    raw_data: Mapping[str, Any],
    *,
    security_ids: tuple[SecurityId, ...],
    adjustment: Adjustment,
    observed_at: datetime,
    amount_multiplier: Decimal,
) -> dict[SecurityId, tuple[DailyBar, ...]]:
    """Map TdxQuant batch get_market_data output by security."""
    return {
        security_id: map_daily_bars(
            raw_data,
            security_id=security_id,
            adjustment=adjustment,
            observed_at=observed_at,
            amount_multiplier=amount_multiplier,
        )
        for security_id in security_ids
    }


def map_market_snapshot(
    raw_snapshot: Mapping[str, Any],
    *,
    security_id: SecurityId,
    observed_at: datetime,
    amount_multiplier: Decimal,
) -> MarketSnapshot:
    """Map a TdxQuant market snapshot to a MarketSnapshot."""
    last_price = _required_any_decimal(raw_snapshot, FIELD_LAST_PRICE_CANDIDATES)
    try:
        return MarketSnapshot(
            security_id=security_id,
            last_price=last_price,
            change_percent=_snapshot_change_percent(raw_snapshot, last_price),
            volume=_required_any_int(raw_snapshot, FIELD_VOLUME_CANDIDATES),
            turnover=_required_any_decimal(raw_snapshot, FIELD_AMOUNT_CANDIDATES)
            * amount_multiplier,
            source=DataSource.TDXQUANT,
            observed_at=observed_at,
        )
    except DomainError as exc:
        raise TdxQuantMappingError("TdxQuant snapshot violates domain invariants") from exc


def _snapshot_change_percent(
    raw_snapshot: Mapping[str, Any],
    last_price: Decimal,
) -> Decimal | None:
    change_percent = _optional_any_decimal(raw_snapshot, FIELD_CHANGE_PERCENT_CANDIDATES)
    if change_percent is not None:
        return change_percent
    previous_close = _optional_any_decimal(raw_snapshot, FIELD_PREVIOUS_CLOSE_CANDIDATES)
    if previous_close is None or previous_close == Decimal("0"):
        return None
    return (last_price - previous_close) / previous_close * Decimal("100")


def _require_fields(raw_data: Mapping[str, Any], field_names: tuple[str, ...]) -> None:
    for field_name in field_names:
        if field_name not in raw_data:
            raise TdxQuantMappingError(f"missing required TdxQuant field: {field_name}")


def _field_items(frame: Any, symbol: str) -> tuple[tuple[Any, Any], ...]:
    columns = tuple(getattr(frame, "columns", ()))
    index = tuple(getattr(frame, "index", ()))
    if symbol in columns:
        return tuple(frame[symbol].items())
    if symbol in index:
        return tuple(frame.loc[symbol].items())
    raise TdxQuantMappingError(f"TdxQuant field does not contain symbol: {symbol}")


def _to_date(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if len(text) >= 8 and text[:8].isdigit():
        text = f"{text[:4]}-{text[4:6]}-{text[6:8]}"
    try:
        return date.fromisoformat(text[:10])
    except ValueError as exc:
        raise TdxQuantMappingError(f"invalid TdxQuant trade date: {value}") from exc


def _required_decimal(row: Mapping[str, Any], field_name: str) -> Decimal:
    if field_name not in row or _is_missing(row[field_name]):
        raise TdxQuantMappingError(f"missing required TdxQuant field: {field_name}")
    return _to_decimal(row[field_name], field_name)


def _optional_decimal(
    row: Mapping[str, Any],
    field_name: str,
    default: Decimal,
) -> Decimal:
    if field_name not in row or _is_missing(row[field_name]):
        return default
    return _to_decimal(row[field_name], field_name)


def _required_any_decimal(row: Mapping[str, Any], field_names: tuple[str, ...]) -> Decimal:
    for field_name in field_names:
        if field_name in row and not _is_missing(row[field_name]):
            return _to_decimal(row[field_name], field_name)
    raise TdxQuantMappingError(f"missing required TdxQuant field: {'/'.join(field_names)}")


def _optional_any_decimal(row: Mapping[str, Any], field_names: tuple[str, ...]) -> Decimal | None:
    for field_name in field_names:
        if field_name in row and not _is_missing(row[field_name]):
            return _to_decimal(row[field_name], field_name)
    return None


def _required_any_int(row: Mapping[str, Any], field_names: tuple[str, ...]) -> int:
    decimal = _required_any_decimal(row, field_names)
    if decimal != decimal.to_integral_value():
        raise TdxQuantMappingError(f"integer field has fractional value: {'/'.join(field_names)}")
    return int(decimal)


def _required_int(row: Mapping[str, Any], field_name: str) -> int:
    decimal = _required_decimal(row, field_name)
    if decimal != decimal.to_integral_value():
        raise TdxQuantMappingError(f"integer field has fractional value: {field_name}")
    return int(decimal)


def _to_decimal(value: object, field_name: str) -> Decimal:
    try:
        decimal = Decimal(str(value).strip().replace(",", ""))
    except (InvalidOperation, ValueError) as exc:
        raise TdxQuantMappingError(f"invalid decimal field: {field_name}") from exc
    if not decimal.is_finite():
        raise TdxQuantMappingError(f"non-finite decimal field: {field_name}")
    return decimal


def _is_missing(value: object) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and isnan(value):
        return True
    return isinstance(value, str) and value.strip() in _MISSING_STRINGS
