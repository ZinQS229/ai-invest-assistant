"""Tests for security reference-data models."""

from dataclasses import FrozenInstanceError
from datetime import date

import pytest

from ai_invest_assistant.domain import Currency, DomainError, Market, Security, SecurityId


@pytest.mark.parametrize(
    ("market", "code", "expected"),
    [
        (Market.SHANGHAI, "600519", "600519.SH"),
        (Market.SHENZHEN, "000001", "000001.SZ"),
        (Market.BEIJING, "430047", "430047.BJ"),
    ],
)
def test_security_id_has_stable_string_representation(
    market: Market, code: str, expected: str
) -> None:
    assert str(SecurityId(market=market, code=code)) == expected


@pytest.mark.parametrize("code", ["", "12345", "1234567", "ABC123", "１２３４５６", " 00001"])
def test_security_id_rejects_invalid_a_share_code(code: str) -> None:
    with pytest.raises(DomainError):
        SecurityId(market=Market.SHANGHAI, code=code)


def test_security_accepts_valid_reference_data() -> None:
    security = Security(
        security_id=SecurityId(Market.SHANGHAI, "600519"),
        name="贵州茅台",
        currency=Currency.CNY,
        listed_on=date(2001, 8, 27),
    )

    assert security.name == "贵州茅台"
    assert security.delisted_on is None


def test_security_rejects_blank_name() -> None:
    with pytest.raises(DomainError, match="name"):
        Security(SecurityId(Market.SHANGHAI, "600519"), "  ", Currency.CNY)


def test_security_rejects_delisting_before_listing() -> None:
    with pytest.raises(DomainError, match="delisted_on"):
        Security(
            SecurityId(Market.SHANGHAI, "600519"),
            "贵州茅台",
            Currency.CNY,
            listed_on=date(2001, 8, 27),
            delisted_on=date(2001, 8, 26),
        )


def test_security_id_is_immutable() -> None:
    security_id = SecurityId(Market.SHANGHAI, "600519")

    with pytest.raises(FrozenInstanceError):
        security_id.code = "000001"  # type: ignore[misc]
