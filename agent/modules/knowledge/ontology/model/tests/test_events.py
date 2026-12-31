"""07 只读核对事件声明和样例凭据，不推断实际投递、执行或结算。"""
import json
from pathlib import Path
import subprocess
import sys
import unittest

from modules.knowledge.ontology.model.tests.test_business import row, solution
from modules.knowledge.ontology.model.tests.test_domains import check


def signed(**attrs):
    definition = dict(subject="包裹", scope="本次配送", credential="签收回单",
                      identity_basis="配送单号和包裹号")
    return row("BE-SIGNED", "BS-A", definition | attrs)


def receipt(**fields):
    return dict(fact_id="D1-A", occurred_at="2026-05-01T10:00:00+08:00",
                confirmed_at="2026-05-01T11:00:00+08:00") | fields


def consumption(**fields):
    return dict(event="BE-SIGNED", purpose="advance", mode="verify_existing",
                correlation="配送单号", match="必要包裹", completion="全部核实") | fields


class Events(unittest.TestCase):
    def test_fact_can_stand_alone_and_a_request_is_not_evidence(self):
        request = row("ACT-REFUND", "BS-A", dict(request="请求退款"))
        graph = check(solution(), request, signed())
        self.assertEqual([], graph["BE-SIGNED"]["incoming"])
        self.assertEqual("签收回单", graph["BE-SIGNED"]["credential"])
        self.assertEqual("配送单号和包裹号", graph["BE-SIGNED"]["identity_basis"])
        for field in signed()["attributes"]:
            incomplete = signed()
            del incomplete["attributes"][field]
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                check(solution(), incomplete)
        with self.assertRaisesRegex(ValueError, "BE-SIGNED.*属性"):
            check(solution(), signed(request="请求签收"))

    def test_b09_repeat_notifications_share_one_fact_and_two_business_times(self):
        first = receipt(message_id="M1")
        retry = receipt(message_id="M2")
        event = signed(observations=[retry, first, retry, receipt(fact_id="D1-B")])
        facts = check(solution(), event)["BE-SIGNED"]["facts"]
        self.assertEqual({"D1-A", "D1-B"}, set(facts))
        self.assertEqual(["M1", "M2"], facts["D1-A"]["message_ids"])
        self.assertEqual([], facts["D1-B"]["message_ids"])
        self.assertEqual("2026-05-01T10:00:00+08:00", facts["D1-A"]["occurred_at"])
        self.assertEqual("2026-05-01T11:00:00+08:00", facts["D1-A"]["confirmed_at"])
        for invalid in (receipt(fact_id="BE-SIGNED"), receipt(fact_id="M1"),
                        receipt(message_id="D1-A"), receipt(confirmed_at="2026-05-01T12:00:00+08:00")):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "BE-SIGNED"):
                check(solution(), signed(observations=[first, invalid]))

    def test_evidence_requires_both_instants_and_cannot_predate_occurrence(self):
        invalid = [receipt(confirmed_at="2026-05-01T01:59:59Z"),
                   receipt(occurred_at="2026-05-01T10:00:00"), receipt(confirmed_at="通知送达时间")]
        for field in ("occurred_at", "confirmed_at", "fact_id"):
            sample = receipt(message_id="M1")
            del sample[field]
            invalid.append(sample)
        for sample in invalid:
            with self.subTest(sample=sample), self.assertRaisesRegex(ValueError, "BE-SIGNED"):
                check(solution(), signed(observations=[sample]))
        check(solution(), signed(observations=[receipt(confirmed_at="2026-05-01T02:00:00Z")]))

    def test_only_bp_consumes_and_legacy_scenario_is_version_bound(self):
        cli = Path(__file__).resolve().parents[3] / "instance/cli/scripts/validate_knowledge.py"
        legacy = row("SCN-A", "BS-A", handles=["BE-SIGNED"])
        bp = row("BP-A", "BS-A", dict(consumptions=[consumption()]))
        for model, event, consumer, code in (
            ("definitions-1", row("BE-SIGNED", "BS-A"), legacy, 0),
            ("definitions-2", signed(), legacy, 1),
            ("definitions-2", signed(), bp, 0),
        ):
            snapshot = dict(model=model, validation="full", definitions=[solution(), event, consumer])
            result = subprocess.run([sys.executable, "-B", str(cli), "--definitions", "--json"],
                                    input=json.dumps(snapshot), text=True, capture_output=True)
            self.assertEqual(code, result.returncode, result.stdout + result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual("FAIL" if code else "PASS", report["status"])
            if code:
                self.assertRegex(report["checks"][0]["evidence"], "SCN-A.*handles")
        for kind in ("SCN", "ACT", "BR", "BP"):
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, "handles"):
                check(solution(), signed(), row(kind + "-A", "BS-A", handles=["BE-SIGNED"]))
        for field in consumption():
            incomplete = consumption()
            del incomplete[field]
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "BP-A"):
                check(solution(), signed(), row("BP-A", "BS-A", dict(consumptions=[incomplete])))

    def test_late_payment_confirmation_does_not_make_an_old_fact_new(self):
        paid = row("BE-PAID", "BS-A", dict(subject="支付单", scope="单笔", credential="支付凭据",
                                          identity_basis="支付流水号", observations=[receipt(fact_id="P1")]))
        use = consumption(event="BE-PAID", fact_id="P1", correlation="支付流水号",
                          match="当前订单", completion="已支付")
        def preview_payment(**patch):
            bp = row("BP-PAY", "BS-B", dict(consumptions=[use | patch]))
            return check(solution(), solution("BS-B"), bp, paid)

        self.assertEqual([("handles", "BP-PAY")], preview_payment()["BE-PAID"]["incoming"])
        preview_payment(mode="new", purpose="wait", after="2026-05-01T01:59:59Z")
        for invalid in (dict(mode="new", after="2026-05-01T02:00:00Z"),
                        dict(mode="new", after="2026-05-01T02:30:00Z"),
                        dict(mode="new"), dict(fact_id="MISSING")):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "BP-PAY"):
                preview_payment(**invalid)

    def test_b33_revocation_retains_signoff_and_requires_review_without_cascade(self):
        from modules.knowledge.ontology.model.tests.test_delivery import system

        original = receipt()
        revoked = receipt(fact_id="REV-1", revokes="D1-A", basis="误签核查单",
                          occurred_at="2026-05-02T10:00:00Z", confirmed_at="2026-05-02T11:00:00Z")
        review = consumption(fact_id="REV-1", review_rule="BR-REVIEW", purpose="start")
        rows = system() + [row("EVT-SIGNED", "SYS-A", direct=["BE-SIGNED"]),
                           row("APP-A", "SYS-A"), row("MS-A", "APP-A", context=["BC-A"]),
                           solution("BS-B"), row("BR-REVIEW", "BS-B"),
                           row("BP-SETTLE", "BS-B", dict(consumptions=[consumption(fact_id="D1-A")]))]

        def walk(change=revoked, use=review, **options):
            bp = row("BP-REVIEW", "BS-B", dict(consumptions=[use] if use else []))
            return check(*rows, bp, signed(observations=[change, original]), **options)

        graph = walk()
        event = graph["BE-SIGNED"]
        self.assertEqual("2026-05-01T10:00:00+08:00", event["facts"]["D1-A"]["occurred_at"])
        self.assertEqual("D1-A", event["facts"]["REV-1"]["revokes"])
        self.assertEqual("误签核查单", event["facts"]["REV-1"]["basis"])
        self.assertIn(("handles", "BP-SETTLE"), event["incoming"])
        self.assertIn(("handles", "BP-REVIEW"), event["incoming"])
        self.assertEqual([review], graph["BP-REVIEW"]["consumptions"])
        self.assertEqual([("review_rule", "BP-REVIEW")], graph["BR-REVIEW"]["incoming"])
        self.assertIn(("belongs_to", "BE-SIGNED"), graph["BS-A"]["incoming"])
        self.assertIn(("direct", "EVT-SIGNED"), event["incoming"])
        self.assertIn(("belongs_to", "SYS-A"), graph["EVT-SIGNED"]["edges"])
        self.assertIn(("belongs_to", "APP-A"), graph["SYS-A"]["incoming"])
        partial = walk(visible=["BE-SIGNED", "BP-REVIEW"])
        self.assertNotIn("BR-REVIEW", str(partial))
        self.assertNotIn("BP-SETTLE", str(partial))
        self.assertNotIn("EVT-SIGNED", str(partial))
        self.assertNotIn("REV-1", str(walk(visible=["BP-REVIEW", "BR-REVIEW"])))
        corrected = dict(revoked, corrects="D1-A")
        del corrected["revokes"]
        walk(corrected)
        for patch in (dict(revokes="UNKNOWN"), dict(revokes="REV-1"), dict(basis=""),
                      dict(corrects="D1-A"), dict(auto_revoke=True)):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                walk(revoked | patch)
        for bad in (None, consumption(fact_id="REV-1"), review | dict(fact_id="D1-A"),
                    review | dict(review_rule="BP-SETTLE"), review | dict(auto_revoke=True)):
            with self.subTest(use=bad), self.assertRaises(ValueError):
                walk(use=bad)
