"""Shared trust-v2 compatibility tests against the frozen docs-okf formula."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
import sys
import unittest

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parents[3]
TOOLS_DIR = REPO_ROOT / "agent/scripts/tools"
OKF_SCRIPTS = REPO_ROOT / "agent/skills/docs-okf/scripts"
for path in (str(TOOLS_DIR), str(OKF_SCRIPTS)):
    if path not in sys.path:
        sys.path.insert(0, path)

from knowledge_validation.trust_v2 import (  # noqa: E402
    FRESHNESS_WEIGHT,
    WEIGHTS,
    TrustScore,
    _label_for,
    aggregate_status,
    score_entity,
)
from okf_index.trust import score_entity as legacy_score_entity  # noqa: E402

NOW = datetime(2026, 6, 1, 12, 0, 0)


def _at(days: int) -> str:
    return (NOW - timedelta(days=days)).isoformat()


def _score(**overrides: object) -> TrustScore:
    params = {
        "identity_status": "PASS",
        "relation_status": "PASS",
        "reference_status": "PASS",
        "timestamp": _at(0),
        "official_trust_tier": "verified",
        "now": NOW,
    }
    params.update(overrides)
    return score_entity(**params)  # type: ignore[arg-type]


class TrustV2CompatibilityTests(unittest.TestCase):
    def test_weights_are_30_25_25_20(self) -> None:
        self.assertEqual(
            dict(WEIGHTS),
            {"identity": 30, "relations": 25, "references": 25},
        )
        self.assertEqual(FRESHNESS_WEIGHT, 20)
        self.assertEqual(sum(weight for _name, weight in WEIGHTS) + FRESHNESS_WEIGHT, 100)

    def test_fail_maps_to_low(self) -> None:
        identity_fail = _score(identity_status="FAIL")
        self.assertEqual(identity_fail.score, 70)
        self.assertEqual(identity_fail.label, "low")

        relation_fail = _score(relation_status="FAIL")
        self.assertEqual(relation_fail.score, 75)
        self.assertEqual(relation_fail.label, "low")

    def test_unverified_caps_at_79_and_medium(self) -> None:
        capped = _score(official_trust_tier="unverified")
        self.assertEqual(capped.score, 79)
        self.assertEqual(capped.label, "medium")
        self.assertEqual(capped.official_trust_tier, "unverified")

    def test_bands_are_0_49_50_79_80_100(self) -> None:
        expectations = (
            (0, "low"),
            (49, "low"),
            (50, "medium"),
            (79, "medium"),
            (80, "high"),
            (100, "high"),
        )
        for score, label in expectations:
            self.assertEqual(_label_for(score), label, score)

    def test_docs_okf_reexports_the_shared_function(self) -> None:
        self.assertIs(legacy_score_entity, score_entity)
        self.assertEqual(aggregate_status(["PASS", "LAYER_CROSS"]), "PASS")


if __name__ == "__main__":
    unittest.main()
