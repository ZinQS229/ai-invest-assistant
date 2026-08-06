"""Tests for shared domain value types."""

from ai_invest_assistant.domain import Adjustment, Currency, DataSource, DomainError, Market


def test_domain_enums_have_stable_values() -> None:
    assert Currency.CNY.value == "CNY"
    assert Currency.HKD.value == "HKD"
    assert Currency.USD.value == "USD"
    assert Market.SHANGHAI.value == "SH"
    assert Market.SHENZHEN.value == "SZ"
    assert Market.BEIJING.value == "BJ"
    assert DataSource.AKSHARE.value == "AKSHARE"
    assert {item.value for item in Adjustment} == {"NONE", "FORWARD", "BACKWARD"}


def test_domain_error_is_a_value_error() -> None:
    assert issubclass(DomainError, ValueError)
