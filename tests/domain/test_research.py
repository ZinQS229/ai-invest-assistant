"""Tests for auditable research domain models."""

from dataclasses import FrozenInstanceError
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from ai_invest_assistant.domain import (
    AnalysisConclusion,
    ConditionalTradePlan,
    DomainError,
    Evidence,
    EvidenceCategory,
    Market,
    SecurityId,
)

SECURITY_ID = SecurityId(Market.SHANGHAI, "600519")
NOW = datetime(2026, 8, 6, 10, 30, tzinfo=UTC)


def make_evidence(**changes: object) -> Evidence:
    values: dict[str, object] = {
        "evidence_id": "evidence-1",
        "category": EvidenceCategory.FINANCIAL,
        "title": "Quarterly revenue",
        "content": "Reported revenue increased year over year.",
        "source_name": "Issuer filing",
        "source_reference": "https://example.invalid/filing",
        "published_at": NOW,
        "observed_at": NOW,
    }
    values.update(changes)
    return Evidence(**values)  # type: ignore[arg-type]


def make_conclusion(**changes: object) -> AnalysisConclusion:
    values: dict[str, object] = {
        "security_id": SECURITY_ID,
        "generated_at": NOW,
        "summary": "Evidence supports further research.",
        "strengths": ("Stable cash flow",),
        "risks": ("Valuation risk",),
        "evidence_ids": ("evidence-1",),
        "confidence": Decimal("0.7"),
    }
    values.update(changes)
    return AnalysisConclusion(**values)  # type: ignore[arg-type]


def make_plan(**changes: object) -> ConditionalTradePlan:
    values: dict[str, object] = {
        "security_id": SECURITY_ID,
        "created_at": NOW,
        "valid_until": date(2026, 8, 20),
        "thesis": "Observe only while the documented assumptions remain valid.",
        "entry_conditions": ("Price confirms support",),
        "avoid_conditions": ("Material announcement is pending",),
        "stop_conditions": ("Price closes below risk threshold",),
        "take_profit_conditions": ("Valuation reaches the review range",),
        "invalidation_conditions": ("Core financial assumption deteriorates",),
        "max_position_percent": Decimal("5"),
        "evidence_ids": ("evidence-1",),
    }
    values.update(changes)
    return ConditionalTradePlan(**values)  # type: ignore[arg-type]


def test_evidence_accepts_traceable_content() -> None:
    evidence = make_evidence()

    assert evidence.category is EvidenceCategory.FINANCIAL
    assert evidence.evidence_id == "evidence-1"


@pytest.mark.parametrize("field_name", ["evidence_id", "title", "content", "source_name"])
def test_evidence_rejects_blank_required_text(field_name: str) -> None:
    with pytest.raises(DomainError, match=field_name):
        make_evidence(**{field_name: "  "})


@pytest.mark.parametrize("field_name", ["published_at", "observed_at"])
def test_evidence_rejects_naive_datetime(field_name: str) -> None:
    with pytest.raises(DomainError, match="timezone-aware"):
        make_evidence(**{field_name: datetime(2026, 8, 6, 10, 30)})


def test_evidence_accepts_publication_before_observation() -> None:
    published_at = datetime(2026, 8, 5, 10, 30, tzinfo=UTC)

    assert make_evidence(published_at=published_at).published_at == published_at


def test_evidence_rejects_publication_after_observation() -> None:
    published_at = datetime(2026, 8, 6, 10, 31, tzinfo=UTC)

    with pytest.raises(DomainError, match="later than observed_at"):
        make_evidence(published_at=published_at)


def test_analysis_conclusion_accepts_valid_values() -> None:
    conclusion = make_conclusion()

    assert conclusion.confidence == Decimal("0.7")
    assert conclusion.risks == ("Valuation risk",)


@pytest.mark.parametrize(
    "confidence",
    [Decimal("-0.01"), Decimal("1.01"), Decimal("NaN"), Decimal("Infinity")],
)
def test_analysis_conclusion_rejects_invalid_confidence(confidence: Decimal) -> None:
    with pytest.raises(DomainError):
        make_conclusion(confidence=confidence)


def test_analysis_conclusion_rejects_naive_generation_time() -> None:
    with pytest.raises(DomainError, match="timezone-aware"):
        make_conclusion(generated_at=datetime(2026, 8, 6, 10, 30))


def test_analysis_conclusion_is_immutable() -> None:
    conclusion = make_conclusion()

    with pytest.raises(FrozenInstanceError):
        conclusion.summary = "Changed"  # type: ignore[misc]


def test_conditional_trade_plan_accepts_valid_values() -> None:
    plan = make_plan()

    assert plan.max_position_percent == Decimal("5")
    assert plan.entry_conditions == ("Price confirms support",)


@pytest.mark.parametrize(
    "max_position_percent",
    [Decimal("0"), Decimal("-1"), Decimal("100.01"), Decimal("NaN"), Decimal("Infinity")],
)
def test_conditional_trade_plan_rejects_invalid_position_limit(
    max_position_percent: Decimal,
) -> None:
    with pytest.raises(DomainError):
        make_plan(max_position_percent=max_position_percent)


@pytest.mark.parametrize(
    "field_name",
    ["entry_conditions", "stop_conditions", "invalidation_conditions"],
)
def test_conditional_trade_plan_requires_core_conditions(field_name: str) -> None:
    with pytest.raises(DomainError, match=field_name):
        make_plan(**{field_name: ()})


@pytest.mark.parametrize(
    "field_name",
    [
        "entry_conditions",
        "avoid_conditions",
        "stop_conditions",
        "take_profit_conditions",
        "invalidation_conditions",
        "evidence_ids",
    ],
)
def test_conditional_trade_plan_rejects_blank_items(field_name: str) -> None:
    with pytest.raises(DomainError, match=field_name):
        make_plan(**{field_name: ("  ",)})


def test_conditional_trade_plan_rejects_expired_creation() -> None:
    with pytest.raises(DomainError, match="valid_until"):
        make_plan(valid_until=date(2026, 8, 5))


def test_conditional_trade_plan_rejects_naive_creation_time() -> None:
    with pytest.raises(DomainError, match="timezone-aware"):
        make_plan(created_at=datetime(2026, 8, 6, 10, 30))


def test_conditional_trade_plan_is_immutable() -> None:
    plan = make_plan()

    with pytest.raises(FrozenInstanceError):
        plan.thesis = "Changed"  # type: ignore[misc]
