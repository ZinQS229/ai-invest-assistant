"""Screening engine orchestration."""

from decimal import Decimal

from .base import ScreeningContext, ScreeningRule
from .errors import ScreeningError
from .result import RuleResult, ScreeningResult


class ScreeningEngine:
    """Run screening rules in a stable order and aggregate scores."""

    def __init__(
        self,
        rules: tuple[ScreeningRule, ...],
        pass_score: Decimal,
    ) -> None:
        if not isinstance(rules, tuple):
            raise ScreeningError("rules must be a tuple")
        if not rules:
            raise ScreeningError("rules must not be empty")
        _require_pass_score(pass_score)
        names: set[str] = set()
        for rule in rules:
            if not isinstance(rule.name, str) or not rule.name.strip():
                raise ScreeningError("rule name must not be blank")
            if rule.name in names:
                raise ScreeningError(f"duplicate rule name: {rule.name}")
            names.add(rule.name)
        self._rules = rules
        self._pass_score = pass_score

    def evaluate(self, context: ScreeningContext) -> ScreeningResult:
        """Evaluate every configured rule and return an aggregate result."""
        rule_results = tuple(rule.evaluate(context) for rule in self._rules)
        total_score = _average_score(rule_results)
        return ScreeningResult(
            security_id=context.security.security_id,
            passed=total_score >= self._pass_score,
            total_score=total_score,
            rule_results=rule_results,
        )


def _require_pass_score(value: Decimal) -> None:
    if not isinstance(value, Decimal):
        raise ScreeningError("pass_score must be a Decimal")
    if not value.is_finite():
        raise ScreeningError("pass_score must be finite")
    if value < Decimal("0") or value > Decimal("100"):
        raise ScreeningError("pass_score must be between 0 and 100")


def _average_score(results: tuple[RuleResult, ...]) -> Decimal:
    return sum((result.score for result in results), Decimal("0")) / Decimal(len(results))
