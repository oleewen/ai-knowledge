"""Trust score formula tests for okf-index."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from okf_index.trust import TrustScore, aggregate_status, score_entity  # noqa: E402

NOW = datetime(2026, 6, 1, 12, 0, 0)
NOW_UTC = datetime(2026, 6, 1, 12, 0, 0, tzinfo=timezone.utc)
FORMULA = "ai-knowledge/trust-v1"


def _at(days: int, *, seconds: int = 0, base: datetime = NOW) -> str:
    return (base - timedelta(days=days, seconds=seconds)).isoformat()


def _score(**overrides: object) -> TrustScore:
    params = {
        "identity_status": "PASS",
        "relation_status": "PASS",
        "reference_status": "PASS",
        "fact_status": "PASS",
        "timestamp": _at(0),
        "official_trust_tier": "verified",
        "now": NOW,
    }
    params.update(overrides)
    return score_entity(**params)  # type: ignore[arg-type]


class AggregateStatusTests(unittest.TestCase):
    def test_empty_list_is_not_applicable(self) -> None:
        self.assertEqual(aggregate_status([]), "NOT_APPLICABLE")

    def test_fail_outranks_every_other_status(self) -> None:
        self.assertEqual(aggregate_status(["PASS", "FAIL"]), "FAIL")
        self.assertEqual(aggregate_status(["UNVERIFIED", "NOT_RUN", "FAIL"]), "FAIL")

    def test_unverified_outranks_not_run_and_pass(self) -> None:
        self.assertEqual(aggregate_status(["PASS", "UNVERIFIED"]), "UNVERIFIED")
        self.assertEqual(aggregate_status(["NOT_RUN", "UNVERIFIED", "PASS"]), "UNVERIFIED")

    def test_not_run_outranks_pass_and_not_applicable(self) -> None:
        self.assertEqual(aggregate_status(["PASS", "NOT_RUN"]), "NOT_RUN")
        self.assertEqual(aggregate_status(["NOT_APPLICABLE", "NOT_RUN"]), "NOT_RUN")

    def test_all_not_applicable(self) -> None:
        self.assertEqual(
            aggregate_status(["NOT_APPLICABLE", "NOT_APPLICABLE"]),
            "NOT_APPLICABLE",
        )

    def test_pass_when_remaining_statuses_are_pass_or_not_applicable(self) -> None:
        self.assertEqual(aggregate_status(["PASS"]), "PASS")
        self.assertEqual(aggregate_status(["PASS", "NOT_APPLICABLE"]), "PASS")
        self.assertEqual(aggregate_status(["PASS", "PASS"]), "PASS")


class TrustScoreTests(unittest.TestCase):
    def test_all_pass_fresh_verified_is_high(self) -> None:
        result = _score()
        self.assertIsInstance(result, TrustScore)
        self.assertEqual(result.score, 100)
        self.assertEqual(result.label, "high")
        self.assertEqual(result.formula, FORMULA)
        self.assertEqual(result.official_trust_tier, "verified")
        self.assertEqual(
            result.basis,
            {
                "identity": "PASS",
                "relations": "PASS",
                "references": "PASS",
                "facts": "PASS",
                "freshness": "PASS",
            },
        )

    def test_fail_forces_low_without_zeroing_the_numeric_score(self) -> None:
        identity_fail = _score(identity_status="FAIL")
        self.assertEqual(identity_fail.score, 75)
        self.assertEqual(identity_fail.label, "low")
        self.assertEqual(identity_fail.basis["identity"], "FAIL")

        # Relations are 20 points, so a single FAIL still leaves a high-band number.
        relation_fail = _score(relation_status="FAIL")
        self.assertEqual(relation_fail.score, 80)
        self.assertEqual(relation_fail.label, "low")

        reference_fail = _score(reference_status="FAIL")
        self.assertEqual(reference_fail.score, 80)
        self.assertEqual(reference_fail.label, "low")

        fact_fail = _score(fact_status="FAIL")
        self.assertEqual(fact_fail.score, 80)
        self.assertEqual(fact_fail.label, "low")

    def test_unverified_and_not_run_score_zero_for_that_dimension(self) -> None:
        unverified = _score(identity_status="UNVERIFIED")
        self.assertEqual(unverified.score, 75)
        self.assertEqual(unverified.label, "medium")
        self.assertEqual(unverified.basis["identity"], "UNVERIFIED")

        not_run = _score(reference_status="NOT_RUN")
        self.assertEqual(not_run.score, 80)
        self.assertEqual(not_run.label, "high")
        self.assertEqual(not_run.basis["references"], "NOT_RUN")

        both = _score(relation_status="UNVERIFIED", fact_status="NOT_RUN")
        # 100 - 20 - 20 = 60, then facts=NOT_RUN caps the label at medium.
        self.assertEqual(both.score, 60)
        self.assertEqual(both.label, "medium")

    def test_not_applicable_is_removed_and_remaining_weights_renormalize(self) -> None:
        identity_dropped = _score(identity_status="NOT_APPLICABLE")
        self.assertEqual(identity_dropped.score, 100)
        self.assertEqual(identity_dropped.label, "high")
        self.assertEqual(identity_dropped.basis["identity"], "NOT_APPLICABLE")

        # Dropping points without renormalizing would score 55, not 100.
        two_dropped = _score(
            identity_status="NOT_APPLICABLE",
            fact_status="NOT_APPLICABLE",
        )
        self.assertEqual(two_dropped.score, 100)
        self.assertEqual(two_dropped.label, "high")

        partial = _score(
            identity_status="NOT_APPLICABLE",
            relation_status="UNVERIFIED",
        )
        # earned 55 / remaining 75 * 100 = 73.333... -> 73
        self.assertEqual(partial.score, 73)
        self.assertEqual(partial.label, "medium")

    def test_facts_not_run_caps_label_and_score_at_medium(self) -> None:
        capped = _score(fact_status="NOT_RUN")
        self.assertEqual(capped.score, 79)
        self.assertEqual(capped.label, "medium")
        self.assertEqual(capped.basis["facts"], "NOT_RUN")

        already_medium = _score(
            fact_status="NOT_RUN",
            timestamp=_at(91),
        )
        # 25+20+20+10 = 75, already inside the medium band.
        self.assertEqual(already_medium.score, 75)
        self.assertEqual(already_medium.label, "medium")

        already_low = _score(identity_status="FAIL", fact_status="NOT_RUN")
        self.assertEqual(already_low.score, 55)
        self.assertEqual(already_low.label, "low")

    def test_official_unverified_caps_label_and_score_at_medium(self) -> None:
        capped = _score(official_trust_tier="unverified")
        self.assertEqual(capped.score, 79)
        self.assertEqual(capped.label, "medium")
        self.assertEqual(capped.official_trust_tier, "unverified")
        self.assertEqual(capped.formula, FORMULA)

        already_medium = _score(
            identity_status="UNVERIFIED",
            official_trust_tier="unverified",
        )
        self.assertEqual(already_medium.score, 75)
        self.assertEqual(already_medium.label, "medium")

        already_low = _score(
            identity_status="UNVERIFIED",
            relation_status="UNVERIFIED",
            reference_status="UNVERIFIED",
            fact_status="UNVERIFIED",
            timestamp=_at(366),
            official_trust_tier="unverified",
        )
        self.assertEqual(already_low.score, 0)
        self.assertEqual(already_low.label, "low")

        # FAIL still forces low after the unverified score cap.
        failed = _score(relation_status="FAIL", official_trust_tier="unverified")
        self.assertEqual(failed.score, 79)
        self.assertEqual(failed.label, "low")

    def test_freshness_day_boundaries_are_inclusive_at_the_upper_bound(self) -> None:
        expectations = (
            (90, 0, 100, "high", "PASS"),
            (90, 1, 95, "high", "2/3"),
            (91, 0, 95, "high", "2/3"),
            (180, 0, 95, "high", "2/3"),
            (180, 1, 90, "high", "1/3"),
            (181, 0, 90, "high", "1/3"),
            (365, 0, 90, "high", "1/3"),
            (365, 1, 85, "high", "0"),
            (366, 0, 85, "high", "0"),
        )
        for days, seconds, score, label, freshness in expectations:
            result = _score(timestamp=_at(days, seconds=seconds))
            self.assertEqual(result.score, score, msg="days=%s seconds=%s" % (days, seconds))
            self.assertEqual(result.label, label, msg="days=%s seconds=%s" % (days, seconds))
            self.assertEqual(
                result.basis["freshness"],
                freshness,
                msg="days=%s seconds=%s" % (days, seconds),
            )

    def test_missing_or_unparseable_timestamp_is_not_run(self) -> None:
        for timestamp in (None, "", "   ", "not-a-timestamp", "2026/06/01"):
            result = _score(timestamp=timestamp)
            self.assertEqual(result.basis["freshness"], "NOT_RUN", msg=repr(timestamp))
            self.assertEqual(result.score, 85, msg=repr(timestamp))
            self.assertEqual(result.label, "high", msg=repr(timestamp))

    def test_integer_rounding_uses_half_up(self) -> None:
        # earned 10 / remaining 80 * 100 = 12.5 -> 13
        half = _score(
            identity_status="UNVERIFIED",
            relation_status="UNVERIFIED",
            reference_status="NOT_APPLICABLE",
            fact_status="UNVERIFIED",
            timestamp=_at(180),
        )
        self.assertEqual(half.basis["freshness"], "2/3")
        self.assertEqual(half.score, 13)
        self.assertEqual(half.label, "low")

        # earned 65 / remaining 75 * 100 = 86.666... -> 87
        repeating = _score(identity_status="NOT_APPLICABLE", timestamp=_at(181))
        self.assertEqual(repeating.score, 87)
        self.assertEqual(repeating.label, "high")

        # earned 70 / remaining 75 * 100 = 93.333... -> 93
        two_thirds = _score(identity_status="NOT_APPLICABLE", timestamp=_at(91))
        self.assertEqual(two_thirds.score, 93)

    def test_score_is_clamped_to_zero_and_one_hundred(self) -> None:
        floor = _score(
            identity_status="FAIL",
            relation_status="UNVERIFIED",
            reference_status="NOT_RUN",
            fact_status="FAIL",
            timestamp=_at(400),
        )
        self.assertEqual(floor.score, 0)
        self.assertEqual(floor.label, "low")

        ceiling = _score(timestamp=_at(0))
        self.assertEqual(ceiling.score, 100)
        self.assertEqual(ceiling.label, "high")
        self.assertGreaterEqual(floor.score, 0)
        self.assertLessEqual(ceiling.score, 100)

    def test_timezone_aware_timestamp_uses_aware_now(self) -> None:
        fresh = score_entity(
            "PASS",
            "PASS",
            "PASS",
            "PASS",
            _at(90, base=NOW_UTC),
            "verified",
            now=NOW_UTC,
        )
        self.assertEqual(fresh.score, 100)
        self.assertEqual(fresh.basis["freshness"], "PASS")

        stale = score_entity(
            "PASS",
            "PASS",
            "PASS",
            "PASS",
            (NOW_UTC - timedelta(days=366)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "verified",
            now=NOW_UTC,
        )
        self.assertEqual(stale.score, 85)
        self.assertEqual(stale.basis["freshness"], "0")

    def test_default_now_follows_timestamp_awareness(self) -> None:
        naive = datetime.now().replace(microsecond=0)
        naive_result = score_entity(
            "PASS", "PASS", "PASS", "PASS", naive.isoformat(), "verified"
        )
        self.assertEqual(naive_result.score, 100)
        self.assertEqual(naive_result.basis["freshness"], "PASS")

        aware = datetime.now(timezone.utc).replace(microsecond=0)
        aware_result = score_entity(
            "PASS",
            "PASS",
            "PASS",
            "PASS",
            aware.isoformat(),
            "verified",
        )
        self.assertEqual(aware_result.score, 100)
        self.assertEqual(aware_result.basis["freshness"], "PASS")


if __name__ == "__main__":
    unittest.main()
