"""Tests for screening context and engine."""

from copy import deepcopy
from decimal import Decimal

import pytest

from ai_invest_assistant.screening import (
    RuleResult,
    ScreeningContext,
    ScreeningEngine,
    ScreeningError,
    ScreeningRule,
)

from .conftest import (
    OTHER_SECURITY_ID,
    SECURITY,
    SECURITY_ID,
    make_bar,
    make_bars,
    make_context,
    make_indicator,
)


class FakeRule:
    def __init__(self, name: str, passed: bool, score: Decimal) -> None:
        self._name = name
        self._passed = passed
        self._score = score

    @property
    def name(self) -> str:
        return self._name

    def evaluate(self, context: ScreeningContext) -> RuleResult:
        return RuleResult(self.name, self._passed, self._score, f"{self.name} reason")


def test_protocol_can_be_satisfied_by_fake_rule() -> None:
    rule: ScreeningRule = FakeRule("fake", True, Decimal("100"))

    assert rule.evaluate(make_context()).passed is True


def test_screening_context_accepts_valid_values() -> None:
    indicator = make_indicator("SMA5", (None, Decimal("10"), Decimal("11")))
    context = make_context(indicators={"SMA5": indicator})

    assert context.security == SECURITY
    assert context.indicators["SMA5"] == indicator


def test_screening_context_freezes_indicators_mapping() -> None:
    indicator = make_indicator("SMA5", (Decimal("10"),))
    context = make_context(indicators={"SMA5": indicator})

    with pytest.raises(TypeError):
        context.indicators["SMA20"] = indicator  # type: ignore[index]


def test_screening_context_rejects_empty_bars() -> None:
    with pytest.raises(ScreeningError, match="empty"):
        make_context(bars=())


def test_screening_context_rejects_bar_security_mismatch() -> None:
    bars = (make_bar(index=0, close=Decimal("10"), security_id=OTHER_SECURITY_ID),)

    with pytest.raises(ScreeningError, match="bars"):
        make_context(bars=bars)


def test_screening_context_rejects_indicator_security_mismatch() -> None:
    indicator = make_indicator("SMA5", (Decimal("10"),), security_id=OTHER_SECURITY_ID)

    with pytest.raises(ScreeningError, match="indicator security_id"):
        make_context(indicators={"SMA5": indicator})


def test_screening_context_rejects_blank_indicator_name() -> None:
    indicator = make_indicator("SMA5", (Decimal("10"),))

    with pytest.raises(ScreeningError, match="indicator names"):
        make_context(indicators={"": indicator})


def test_engine_rejects_empty_rules() -> None:
    with pytest.raises(ScreeningError, match="rules"):
        ScreeningEngine((), Decimal("50"))


def test_engine_rejects_non_tuple_rules() -> None:
    with pytest.raises(ScreeningError, match="rules"):
        ScreeningEngine([FakeRule("fake", True, Decimal("100"))], Decimal("50"))  # type: ignore[arg-type]


def test_engine_rejects_blank_rule_name() -> None:
    with pytest.raises(ScreeningError, match="blank"):
        ScreeningEngine((FakeRule("", True, Decimal("100")),), Decimal("50"))


def test_engine_rejects_duplicate_rule_names() -> None:
    rules = (
        FakeRule("duplicate", True, Decimal("100")),
        FakeRule("duplicate", False, Decimal("0")),
    )

    with pytest.raises(ScreeningError, match="duplicate"):
        ScreeningEngine(rules, Decimal("50"))


@pytest.mark.parametrize("pass_score", [Decimal("-1"), Decimal("101"), Decimal("NaN"), 50])
def test_engine_rejects_invalid_pass_score(pass_score: object) -> None:
    with pytest.raises(ScreeningError, match="pass_score"):
        ScreeningEngine(
            (FakeRule("fake", True, Decimal("100")),),
            pass_score,  # type: ignore[arg-type]
        )


def test_engine_evaluates_rules_in_stable_order() -> None:
    rules = (
        FakeRule("first", True, Decimal("100")),
        FakeRule("second", False, Decimal("0")),
        FakeRule("third", True, Decimal("100")),
    )

    result = ScreeningEngine(rules, Decimal("50")).evaluate(make_context())

    assert [rule_result.rule_name for rule_result in result.rule_results] == [
        "first",
        "second",
        "third",
    ]


def test_engine_calculates_average_total_score() -> None:
    rules = (FakeRule("first", True, Decimal("100")), FakeRule("second", False, Decimal("0")))

    result = ScreeningEngine(rules, Decimal("50")).evaluate(make_context())

    assert result.total_score == Decimal("50")
    assert result.passed is True


def test_engine_marks_failed_when_average_is_below_pass_score() -> None:
    rules = (FakeRule("first", True, Decimal("100")), FakeRule("second", False, Decimal("0")))

    result = ScreeningEngine(rules, Decimal("60")).evaluate(make_context())

    assert result.total_score == Decimal("50")
    assert result.passed is False


def test_engine_preserves_security_id() -> None:
    result = ScreeningEngine((FakeRule("fake", True, Decimal("100")),), Decimal("50")).evaluate(
        make_context()
    )

    assert result.security_id == SECURITY_ID


def test_engine_does_not_modify_input() -> None:
    context = make_context(bars=make_bars(["10", "11", "12"]))
    original_bars = deepcopy(context.bars)
    original_indicators = dict(context.indicators)

    ScreeningEngine((FakeRule("fake", True, Decimal("100")),), Decimal("50")).evaluate(context)

    assert context.bars == original_bars
    assert dict(context.indicators) == original_indicators
