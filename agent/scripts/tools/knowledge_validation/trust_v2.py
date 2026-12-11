"""Shared entity trust score for formula ``ai-knowledge/trust-v2``.

Applicable dimension weights are identity 30, relations 25, references 25 and
freshness 20. ``NOT_APPLICABLE`` and ``LAYER_CROSS`` leave the denominator.
``PASS`` takes the full weight; ``UNVERIFIED``, ``FAIL`` and ``NOT_RUN`` take
none. The numeric score is one half-up rounded percentage, then clamped to
0-100. A ``FAIL`` forces ``low``. ``official_trust_tier=unverified`` caps both
score and label at medium. Facts are enforced by the write-time conflict gate
and are not a trust dimension.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from fractions import Fraction
from typing import Optional

FORMULA = "ai-knowledge/trust-v2"

WEIGHTS = (
    ("identity", 30),
    ("relations", 25),
    ("references", 25),
)
FRESHNESS_WEIGHT = 20
STATUSES = frozenset({"PASS", "UNVERIFIED", "FAIL", "NOT_RUN", "NOT_APPLICABLE", "LAYER_CROSS"})
AGGREGATE_PRIORITY = ("FAIL", "UNVERIFIED", "NOT_RUN")
MEDIUM_SCORE_CAP = 79

# Compatibility aliases retained for the frozen docs-okf private surface.
_WEIGHTS = WEIGHTS
_FRESHNESS_WEIGHT = FRESHNESS_WEIGHT
_STATUSES = STATUSES
_AGGREGATE_PRIORITY = AGGREGATE_PRIORITY
_MEDIUM_SCORE_CAP = MEDIUM_SCORE_CAP


@dataclass(frozen=True)
class TrustScore:
    """One entity trust result."""

    score: int
    label: str
    basis: dict[str, str]
    formula: str
    official_trust_tier: str


def aggregate_status(statuses: list[str]) -> str:
    """Collapse per-item statuses into one scoring status.

    Priority is ``FAIL``, then ``UNVERIFIED``, then ``NOT_RUN``. An empty list
    and an all-``NOT_APPLICABLE`` list are ``NOT_APPLICABLE``. A list containing
    ``LAYER_CROSS`` is ``LAYER_CROSS`` unless ``PASS`` is also present. Any
    remaining ``PASS`` is ``PASS``. An unrecognized status is ``UNVERIFIED``.
    """

    if not statuses:
        return "NOT_APPLICABLE"
    present = set(statuses)
    for status in AGGREGATE_PRIORITY:
        if status in present:
            return status
    if present <= {"NOT_APPLICABLE"}:
        return "NOT_APPLICABLE"
    if present <= {"NOT_APPLICABLE", "LAYER_CROSS"}:
        return "LAYER_CROSS" if "LAYER_CROSS" in present else "NOT_APPLICABLE"
    if present <= {"PASS", "NOT_APPLICABLE", "LAYER_CROSS"}:
        return "PASS"
    return "UNVERIFIED"


def score_entity(
    identity_status: str,
    relation_status: str,
    reference_status: str,
    timestamp: Optional[str],
    official_trust_tier: str,
    now: Optional[datetime] = None,
) -> TrustScore:
    """Score one entity and return the fixed ``ai-knowledge/trust-v2`` result."""

    basis: dict[str, str] = {}
    earned = Fraction(0)
    applicable = 0
    any_fail = False
    statuses = {
        "identity": identity_status,
        "relations": relation_status,
        "references": reference_status,
    }
    for name, weight in WEIGHTS:
        status = statuses[name]
        basis[name] = status
        if status == "FAIL":
            any_fail = True
        factor = _status_factor(status)
        if factor is None:
            continue
        applicable += weight
        earned += weight * factor

    fresh_factor, fresh_basis = _freshness(timestamp, now)
    basis["freshness"] = fresh_basis
    applicable += FRESHNESS_WEIGHT
    earned += FRESHNESS_WEIGHT * fresh_factor

    score = _clamp(_round_half_up(_percentage(earned, applicable)))
    label = _label_for(score)
    if official_trust_tier == "unverified":
        if score > MEDIUM_SCORE_CAP:
            score = MEDIUM_SCORE_CAP
        if label == "high":
            label = "medium"
    if any_fail:
        label = "low"
    return TrustScore(
        score=score,
        label=label,
        basis=basis,
        formula=FORMULA,
        official_trust_tier=official_trust_tier,
    )


def _status_factor(status: str) -> Optional[Fraction]:
    if status not in STATUSES:
        raise ValueError("unknown trust status: %s" % status)
    if status in {"NOT_APPLICABLE", "LAYER_CROSS"}:
        return None
    if status == "PASS":
        return Fraction(1)
    return Fraction(0)


def _percentage(earned: Fraction, applicable: int) -> Fraction:
    if applicable <= 0:
        return Fraction(0)
    return earned * 100 / applicable


def _round_half_up(value: Fraction) -> int:
    if value < 0:
        return -_round_half_up(-value)
    shifted = value + Fraction(1, 2)
    return shifted.numerator // shifted.denominator


def _clamp(score: int) -> int:
    if score < 0:
        return 0
    if score > 100:
        return 100
    return score


def _label_for(score: int) -> str:
    if score <= 49:
        return "low"
    if score <= 79:
        return "medium"
    return "high"


def _freshness(timestamp: Optional[str], now: Optional[datetime]) -> tuple[Fraction, str]:
    parsed = _parse_timestamp(timestamp)
    if parsed is None:
        return Fraction(0), "NOT_RUN"
    age = _resolve_now(parsed, now) - parsed
    if age <= timedelta(days=90):
        return Fraction(1), "PASS"
    if age <= timedelta(days=180):
        return Fraction(2, 3), "2/3"
    if age <= timedelta(days=365):
        return Fraction(1, 3), "1/3"
    return Fraction(0), "0"


def _parse_timestamp(timestamp: Optional[str]) -> Optional[datetime]:
    if timestamp is None:
        return None
    text = timestamp.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed


def _resolve_now(parsed: datetime, now: Optional[datetime]) -> datetime:
    if now is not None:
        if parsed.tzinfo is None and now.tzinfo is not None:
            return now.replace(tzinfo=None)
        if parsed.tzinfo is not None and now.tzinfo is None:
            return now.replace(tzinfo=parsed.tzinfo)
        return now
    if parsed.tzinfo is None:
        return datetime.now()
    return datetime.now(parsed.tzinfo)


__all__ = [
    "AGGREGATE_PRIORITY",
    "FORMULA",
    "FRESHNESS_WEIGHT",
    "MEDIUM_SCORE_CAP",
    "STATUSES",
    "TrustScore",
    "WEIGHTS",
    "aggregate_status",
    "score_entity",
]
