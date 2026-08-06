"""Auditable research evidence, conclusions, and conditional plans."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum, unique

from .common import (
    _require_aware_datetime,
    _require_date,
    _require_decimal,
    _require_non_blank,
    _require_string_tuple,
)
from .errors import DomainError
from .security import SecurityId

ZERO = Decimal("0")
ONE = Decimal("1")
ONE_HUNDRED = Decimal("100")


@unique
class EvidenceCategory(StrEnum):
    """Research perspective represented by a piece of evidence."""

    MARKET_DATA = "MARKET_DATA"
    FINANCIAL = "FINANCIAL"
    ANNOUNCEMENT = "ANNOUNCEMENT"
    NEWS = "NEWS"
    INDUSTRY = "INDUSTRY"
    RISK = "RISK"


@dataclass(frozen=True, slots=True)
class Evidence:
    """A traceable fact or source excerpt, not an analysis conclusion."""

    evidence_id: str
    category: EvidenceCategory
    title: str
    content: str
    source_name: str
    source_reference: str | None
    published_at: datetime | None
    observed_at: datetime

    def __post_init__(self) -> None:
        _require_non_blank(self.evidence_id, "evidence_id")
        if not isinstance(self.category, EvidenceCategory):
            raise DomainError("category must be an EvidenceCategory")
        _require_non_blank(self.title, "title")
        _require_non_blank(self.content, "content")
        _require_non_blank(self.source_name, "source_name")
        if self.source_reference is not None:
            _require_non_blank(self.source_reference, "source_reference")
        if self.published_at is not None:
            _require_aware_datetime(self.published_at, "published_at")
        _require_aware_datetime(self.observed_at, "observed_at")
        if self.published_at is not None and self.published_at > self.observed_at:
            raise DomainError("published_at cannot be later than observed_at")


@dataclass(frozen=True, slots=True)
class AnalysisConclusion:
    """Structured, evidence-linked interpretation of a security."""

    security_id: SecurityId
    generated_at: datetime
    summary: str
    strengths: tuple[str, ...]
    risks: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    confidence: Decimal

    def __post_init__(self) -> None:
        if not isinstance(self.security_id, SecurityId):
            raise DomainError("security_id must be a SecurityId")
        _require_aware_datetime(self.generated_at, "generated_at")
        _require_non_blank(self.summary, "summary")
        _require_string_tuple(self.strengths, "strengths")
        _require_string_tuple(self.risks, "risks")
        _require_string_tuple(self.evidence_ids, "evidence_ids")
        _require_decimal(self.confidence, "confidence", minimum=ZERO, maximum=ONE)


@dataclass(frozen=True, slots=True)
class ConditionalTradePlan:
    """Conditional research plan that deliberately contains no execution state."""

    security_id: SecurityId
    created_at: datetime
    valid_until: date
    thesis: str
    entry_conditions: tuple[str, ...]
    avoid_conditions: tuple[str, ...]
    stop_conditions: tuple[str, ...]
    take_profit_conditions: tuple[str, ...]
    invalidation_conditions: tuple[str, ...]
    max_position_percent: Decimal
    evidence_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.security_id, SecurityId):
            raise DomainError("security_id must be a SecurityId")
        _require_aware_datetime(self.created_at, "created_at")
        _require_date(self.valid_until, "valid_until")
        if self.valid_until < self.created_at.date():
            raise DomainError("valid_until cannot be earlier than the creation date")
        _require_non_blank(self.thesis, "thesis")
        _require_string_tuple(self.entry_conditions, "entry_conditions", required=True)
        _require_string_tuple(self.avoid_conditions, "avoid_conditions")
        _require_string_tuple(self.stop_conditions, "stop_conditions", required=True)
        _require_string_tuple(self.take_profit_conditions, "take_profit_conditions")
        _require_string_tuple(
            self.invalidation_conditions,
            "invalidation_conditions",
            required=True,
        )
        _require_decimal(
            self.max_position_percent,
            "max_position_percent",
            minimum=ZERO,
            maximum=ONE_HUNDRED,
            minimum_inclusive=False,
        )
        _require_string_tuple(self.evidence_ids, "evidence_ids")
