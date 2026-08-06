"""Tests for screening result objects."""

from dataclasses import FrozenInstanceError
from decimal import Decimal

import pytest

from ai_invest_assistant.screening import RuleResult, ScreeningError, ScreeningResult

from .conftest import SECURITY_ID


def test_rule_result_accepts_valid_values() -> None:
    result = RuleResult("minimum_turnover", True, Decimal("100"), "enough liquidity")

    assert result.passed is True
    assert result.score == Decimal("100")


def test_rule_result_is_immutable() -> None:
    result = RuleResult("minimum_turnover", True, Decimal("100"), "enough liquidity")

    with pytest.raises(FrozenInstanceError):
        result.score = Decimal("0")  # type: ignore[misc]


@pytest.mark.parametrize(
    "rule_name, passed, score, reason",
    [
        ("", True, Decimal("100"), "reason"),
        ("rule", "yes", Decimal("100"), "reason"),
        ("rule", True, Decimal("-1"), "reason"),
        ("rule", True, Decimal("101"), "reason"),
        ("rule", True, Decimal("NaN"), "reason"),
        ("rule", True, Decimal("100"), ""),
        ("rule", True, 100, "reason"),
    ],
)
def test_rule_result_rejects_invalid_values(
    rule_name: str,
    passed: object,
    score: object,
    reason: str,
) -> None:
    with pytest.raises(ScreeningError):
        RuleResult(rule_name, passed, score, reason)  # type: ignore[arg-type]


def test_screening_result_accepts_valid_values() -> None:
    rule_result = RuleResult("minimum_turnover", True, Decimal("100"), "reason")
    result = ScreeningResult(SECURITY_ID, True, Decimal("100"), (rule_result,))

    assert result.rule_results == (rule_result,)


def test_screening_result_is_immutable() -> None:
    rule_result = RuleResult("minimum_turnover", True, Decimal("100"), "reason")
    result = ScreeningResult(SECURITY_ID, True, Decimal("100"), (rule_result,))

    with pytest.raises(FrozenInstanceError):
        result.passed = False  # type: ignore[misc]


@pytest.mark.parametrize(
    "passed, total_score, rule_results",
    [
        ("yes", Decimal("100"), (RuleResult("rule", True, Decimal("100"), "reason"),)),
        (True, Decimal("-1"), (RuleResult("rule", True, Decimal("100"), "reason"),)),
        (True, Decimal("101"), (RuleResult("rule", True, Decimal("100"), "reason"),)),
        (True, Decimal("100"), ()),
        (True, Decimal("100"), [RuleResult("rule", True, Decimal("100"), "reason")]),
        (True, 100, (RuleResult("rule", True, Decimal("100"), "reason"),)),
    ],
)
def test_screening_result_rejects_invalid_values(
    passed: object,
    total_score: object,
    rule_results: object,
) -> None:
    with pytest.raises(ScreeningError):
        ScreeningResult(
            SECURITY_ID,
            passed,  # type: ignore[arg-type]
            total_score,  # type: ignore[arg-type]
            rule_results,  # type: ignore[arg-type]
        )
