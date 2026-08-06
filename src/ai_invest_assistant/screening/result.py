"""Screening result value objects."""

from dataclasses import dataclass
from decimal import Decimal

from ai_invest_assistant.domain import SecurityId

from .errors import ScreeningError

MIN_SCORE = Decimal("0")
MAX_SCORE = Decimal("100")


@dataclass(frozen=True, slots=True)
class RuleResult:
    """Result of one screening rule evaluation."""

    rule_name: str
    passed: bool
    score: Decimal
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.rule_name, str) or not self.rule_name.strip():
            raise ScreeningError("rule_name must not be blank")
        if not isinstance(self.passed, bool):
            raise ScreeningError("passed must be a bool")
        _require_score(self.score, "score")
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ScreeningError("reason must not be blank")


@dataclass(frozen=True, slots=True)
class ScreeningResult:
    """Auditable aggregate screening output."""

    security_id: SecurityId
    passed: bool
    total_score: Decimal
    rule_results: tuple[RuleResult, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.security_id, SecurityId):
            raise ScreeningError("security_id must be a SecurityId")
        if not isinstance(self.passed, bool):
            raise ScreeningError("passed must be a bool")
        _require_score(self.total_score, "total_score")
        if not isinstance(self.rule_results, tuple):
            raise ScreeningError("rule_results must be a tuple")
        if not self.rule_results:
            raise ScreeningError("rule_results must not be empty")
        for result in self.rule_results:
            if not isinstance(result, RuleResult):
                raise ScreeningError("rule_results must contain RuleResult values")


def passed_result(rule_name: str, reason: str) -> RuleResult:
    """Create a passing rule result with the current scoring policy."""
    return RuleResult(rule_name=rule_name, passed=True, score=MAX_SCORE, reason=reason)


def failed_result(rule_name: str, reason: str) -> RuleResult:
    """Create a failing rule result with the current scoring policy."""
    return RuleResult(rule_name=rule_name, passed=False, score=MIN_SCORE, reason=reason)


def _require_score(value: Decimal, field_name: str) -> None:
    if not isinstance(value, Decimal):
        raise ScreeningError(f"{field_name} must be a Decimal")
    if not value.is_finite():
        raise ScreeningError(f"{field_name} must be finite")
    if value < MIN_SCORE or value > MAX_SCORE:
        raise ScreeningError(f"{field_name} must be between 0 and 100")
