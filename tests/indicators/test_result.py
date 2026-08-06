"""Tests for indicator result objects."""

from dataclasses import FrozenInstanceError
from decimal import Decimal

import pytest

from ai_invest_assistant.domain import Market, SecurityId
from ai_invest_assistant.indicators import IndicatorResult

SECURITY_ID = SecurityId(Market.SHANGHAI, "600519")


def test_indicator_result_accepts_valid_values() -> None:
    result = IndicatorResult(
        name="SMA",
        security_id=SECURITY_ID,
        values=(None, Decimal("10.1")),
        parameters={"window": 5, "price": "close"},
    )

    assert result.values == (None, Decimal("10.1"))
    assert result.parameters["window"] == 5


def test_indicator_result_is_frozen() -> None:
    result = IndicatorResult("SMA", SECURITY_ID, (None,), {"window": 5})

    with pytest.raises(FrozenInstanceError):
        result.name = "EMA"  # type: ignore[misc]


def test_indicator_result_parameters_are_immutable() -> None:
    result = IndicatorResult("SMA", SECURITY_ID, (None,), {"window": 5})

    with pytest.raises(TypeError):
        result.parameters["window"] = 10  # type: ignore[index]


@pytest.mark.parametrize(
    "name, values, parameters",
    [
        ("", (Decimal("1"),), {"window": 5}),
        ("SMA", [Decimal("1")], {"window": 5}),
        ("SMA", (1,), {"window": 5}),
        ("SMA", (Decimal("NaN"),), {"window": 5}),
        ("SMA", (Decimal("1"),), [("window", 5)]),
    ],
)
def test_indicator_result_rejects_invalid_values(
    name: str,
    values: object,
    parameters: object,
) -> None:
    with pytest.raises(ValueError):
        IndicatorResult(
            name=name,
            security_id=SECURITY_ID,
            values=values,  # type: ignore[arg-type]
            parameters=parameters,  # type: ignore[arg-type]
        )
