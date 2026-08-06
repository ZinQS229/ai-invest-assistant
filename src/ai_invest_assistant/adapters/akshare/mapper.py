"""Map AKShare rows to domain objects."""

from collections.abc import Mapping
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from math import isnan
from typing import Any

from ai_invest_assistant.domain import (
    Adjustment,
    Currency,
    DailyBar,
    DataSource,
    DomainError,
    Market,
    MarketSnapshot,
    Security,
    SecurityId,
)

from .errors import MarketDataMappingError

_MISSING_STRINGS = {"", "--", "nan", "none", "null", "NaT"}
_ADJUSTMENT_MAP = {
    Adjustment.NONE: "",
    Adjustment.FORWARD: "qfq",
    Adjustment.BACKWARD: "hfq",
}

FIELD_CODE = "\u4ee3\u7801"
FIELD_SECURITY_CODE = "\u8bc1\u5238\u4ee3\u7801"
FIELD_NAME = "\u540d\u79f0"
FIELD_DATE = "\u65e5\u671f"
FIELD_OPEN = "\u5f00\u76d8"
FIELD_HIGH = "\u6700\u9ad8"
FIELD_LOW = "\u6700\u4f4e"
FIELD_CLOSE = "\u6536\u76d8"
FIELD_PREVIOUS_CLOSE = "\u6628\u6536"
FIELD_LATEST_PRICE = "\u6700\u65b0\u4ef7"
FIELD_CHANGE_PERCENT = "\u6da8\u8dcc\u5e45"
FIELD_VOLUME = "\u6210\u4ea4\u91cf"
FIELD_TURNOVER = "\u6210\u4ea4\u989d"


def adjustment_to_akshare(adjustment: Adjustment) -> str:
    """Map the domain adjustment enum to AKShare's parameter value."""
    try:
        return _ADJUSTMENT_MAP[adjustment]
    except KeyError as exc:
        raise MarketDataMappingError("unsupported adjustment value") from exc


def market_from_code(code: str) -> Market:
    """Identify the A-share market from a six-digit security code."""
    normalized = _normalize_code(code)
    if normalized.startswith("6"):
        return Market.SHANGHAI
    if normalized.startswith(("0", "3")):
        return Market.SHENZHEN
    if normalized.startswith(("4", "8", "9")):
        return Market.BEIJING
    raise MarketDataMappingError(f"cannot identify market for security code {normalized}")


def map_security_row(row: Mapping[str, Any]) -> Security:
    """Map one AKShare spot/list row to a Security."""
    code = _required_code(row)
    name = _required_text(row, FIELD_NAME)
    try:
        return Security(
            security_id=SecurityId(market_from_code(code), code),
            name=name,
            currency=Currency.CNY,
        )
    except DomainError as exc:
        raise MarketDataMappingError("AKShare security row violates domain invariants") from exc


def map_daily_bar_row(
    row: Mapping[str, Any],
    *,
    security_id: SecurityId,
    adjustment: Adjustment,
    observed_at: datetime,
) -> DailyBar:
    """Map one AKShare historical daily row to a DailyBar."""
    try:
        return DailyBar(
            security_id=security_id,
            trade_date=_required_date(row, FIELD_DATE),
            open=_required_decimal(row, FIELD_OPEN),
            high=_required_decimal(row, FIELD_HIGH),
            low=_required_decimal(row, FIELD_LOW),
            close=_required_decimal(row, FIELD_CLOSE),
            previous_close=_optional_decimal(row, FIELD_PREVIOUS_CLOSE),
            volume=_required_int(row, FIELD_VOLUME),
            turnover=_required_decimal(row, FIELD_TURNOVER),
            adjustment=adjustment,
            source=DataSource.AKSHARE,
            observed_at=observed_at,
        )
    except DomainError as exc:
        raise MarketDataMappingError("AKShare daily bar row violates domain invariants") from exc


def map_market_snapshot_row(
    row: Mapping[str, Any],
    *,
    observed_at: datetime,
) -> MarketSnapshot:
    """Map one AKShare spot row to a MarketSnapshot."""
    code = _required_code(row)
    security_id = SecurityId(market_from_code(code), code)
    try:
        return MarketSnapshot(
            security_id=security_id,
            last_price=_required_decimal(row, FIELD_LATEST_PRICE),
            change_percent=_optional_decimal(row, FIELD_CHANGE_PERCENT),
            volume=_required_int(row, FIELD_VOLUME),
            turnover=_required_decimal(row, FIELD_TURNOVER),
            source=DataSource.AKSHARE,
            observed_at=observed_at,
        )
    except DomainError as exc:
        raise MarketDataMappingError("AKShare snapshot row violates domain invariants") from exc


def _required_value(row: Mapping[str, Any], field_name: str) -> Any:
    if field_name not in row:
        raise MarketDataMappingError(f"missing required AKShare field: {field_name}")
    value = row[field_name]
    if _is_missing(value):
        raise MarketDataMappingError(f"empty AKShare field: {field_name}")
    return value


def _optional_value(row: Mapping[str, Any], field_name: str) -> Any | None:
    if field_name not in row:
        return None
    value = row[field_name]
    if _is_missing(value):
        return None
    return value


def _required_text(row: Mapping[str, Any], field_name: str) -> str:
    value = _required_value(row, field_name)
    text = str(value).strip()
    if not text:
        raise MarketDataMappingError(f"empty AKShare field: {field_name}")
    return text


def _required_code(row: Mapping[str, Any]) -> str:
    if FIELD_CODE in row:
        return _normalize_code(_required_value(row, FIELD_CODE))
    if FIELD_SECURITY_CODE in row:
        return _normalize_code(_required_value(row, FIELD_SECURITY_CODE))
    raise MarketDataMappingError(f"missing required AKShare field: {FIELD_CODE}")


def _normalize_code(value: object) -> str:
    if _is_missing(value):
        raise MarketDataMappingError("empty security code")
    if isinstance(value, int):
        code = f"{value:06d}"
    else:
        code = str(value).strip()
        if "." in code:
            code = code.split(".", maxsplit=1)[0]
    if len(code) != 6 or not code.isascii() or not code.isdigit():
        raise MarketDataMappingError(f"invalid security code: {code}")
    return code


def _required_date(row: Mapping[str, Any], field_name: str) -> date:
    value = _required_value(row, field_name)
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError as exc:
        raise MarketDataMappingError(f"invalid date field: {field_name}") from exc


def _required_decimal(row: Mapping[str, Any], field_name: str) -> Decimal:
    return _to_decimal(_required_value(row, field_name), field_name)


def _optional_decimal(row: Mapping[str, Any], field_name: str) -> Decimal | None:
    value = _optional_value(row, field_name)
    if value is None:
        return None
    return _to_decimal(value, field_name)


def _to_decimal(value: object, field_name: str) -> Decimal:
    if _is_missing(value):
        raise MarketDataMappingError(f"empty AKShare field: {field_name}")
    try:
        decimal = Decimal(str(value).strip().replace(",", ""))
    except (InvalidOperation, ValueError) as exc:
        raise MarketDataMappingError(f"invalid decimal field: {field_name}") from exc
    if not decimal.is_finite():
        raise MarketDataMappingError(f"non-finite decimal field: {field_name}")
    return decimal


def _required_int(row: Mapping[str, Any], field_name: str) -> int:
    decimal = _required_decimal(row, field_name)
    if decimal != decimal.to_integral_value():
        raise MarketDataMappingError(f"integer field has fractional value: {field_name}")
    return int(decimal)


def _is_missing(value: object) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and isnan(value):
        return True
    return isinstance(value, str) and value.strip() in _MISSING_STRINGS
