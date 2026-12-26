"""四层联邦的验收与退款变更复评。"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_perspectives_quality_16 as views
import test_system_controls_14 as controls


class Coverage(unittest.TestCase):
    fixture = views.QualityTests.fixture
    put = fixture.put
    dc = fixture.dc
    activity = fixture.activity
    setUp = views.QualityTests.setUp

    def report(self, day="2026-07-01", region="CN", **topic):
        from modules.knowledge.federation.coverage_impact import assess
        facts = dict(business=dict(covered="规程"), product=dict(exempt="纸质"),
                     application=dict(exempt="线下"), data=dict(covered="档案制度"),
                     technical=dict(covered="审计记录"))
        self.put("SCN-SEAL", composition=["BP-SEAL"],
                 quality_requirements=dict(perspectives=facts, **topic))
        return assess(self.root, "SCN-SEAL", "本地", baseline="v2.1", day=day,
                      scope=dict(region=region), consumers=[self.fx.roots["system"] / "docs"])

    def test_manual(self):
        report = self.report()
        self.fixture.verify(self)
        self.assertEqual(("已覆盖", "已承接", 0, "无需承接", "待核实"),
                         tuple(report[k] for k in ("knowledge_completeness", "responsibility_coverage",
                                                   "digital_coverage", "system", "conformity")))

    def test_unpaid_manual_step(self):
        from modules.knowledge.ontology.query.business_solution import rule_applies

        rule = dict(id="BR-REFUND", applicable_scope=dict(paid=True))
        self.assertTrue(rule_applies(rule, scope=dict(paid=True))["matches"])
        unpaid = rule_applies(rule, scope=dict(paid=False))
        self.assertEqual("OUT_OF_SCOPE", unpaid["status"])
        report = self.report(targets=dict(cancel=dict(fulfilled="取消记录"),
                                          refund=dict(exempt=unpaid["reason"])),
                             target_attainment="未达成", governance_progress="整改中")
        self.assertEqual("无需承接", report["targets"]["refund"])
        self.assertEqual(("已承接", 0, "未达成", "整改中", "待核实"),
                         tuple(report[k] for k in ("responsibility_coverage", "digital_coverage",
                                                   "target_attainment", "governance_progress", "conformity")))

    def test_targets(self):
        rows = dict(sign=dict(fulfilled="签收单"), audit=dict(gap="检查确认未审计"), file={})
        result = self.report(targets=rows)
        self.assertEqual(dict(accepted=["sign"], gaps=["audit"], unknown=["file"]), result["summary"])
        self.assertEqual("部分承接", result["responsibility_coverage"])
        for key, expected in (("audit", "未承接"), ("file", "待核实"), ("sign", "已承接")):
            self.assertEqual(expected, self.report(targets={key: rows[key]})["responsibility_coverage"])
        rows.update(paper=dict(exempt="制度豁免"), mixed=dict(fulfilled="已盖章", gap="未签收"),
                    empty=dict(exempt=""))
        self.assertEqual(dict(sign="已承接", audit="未承接", file="待核实", paper="无需承接",
                              mixed="部分承接", empty="待核实"), self.report(targets=rows)["targets"])

    def test_exception(self):
        for key, part in (("SYS-PAY", "通知"), ("SYS-FF", "调度")):
            share = dict(ref="SCN-SEAL#dispatch", part=part, claim="达标", dependency="支付回执")
            self.fx.place([("SYS", key, "application", "system", None)],
                          extras={key: dict(quality_requirements=json.dumps(dict(shares=[share])))})
        exception = dict(approved=True, scope=dict(region="CN"), valid_from="2026-07-01",
                         valid_until="2026-07-31")
        req = dict(local_id="dispatch", condition="支付成功", start="支付", end="启动履约",
                   target=60, measure="秒", basis="承诺", parts=["通知", "调度"],
                   measured=75, exception=exception, end_to_end_evidence="全链路报告")
        for day, region, expected in [("2026-07-31", "CN", "例外符合"), ("2026-07-31", "US", "不符合"),
                                      ("2026-08-01", "CN", "不符合")]:
            result = self.report(day, region, nfr=[req])
            self.assertEqual(expected, result["conformity"])
            exceptions = result["conformity_summary"]["exceptions"]
            self.assertEqual([dict(exception, requirement="SCN-SEAL#dispatch")]
                             if expected == "例外符合" else [], exceptions)
        self.assertTrue(result["requirements"]["SCN-SEAL#dispatch"]["expired"])
        self.assertEqual("不符合", self.report(region=None, nfr=[dict(req, exception=dict(
            exception, scope={"region": None}))])["conformity"])
        exception["approved"] = False
        self.assertEqual("不符合", self.report(nfr=[req])["conformity"])
        req.pop("end_to_end_evidence")
        result = self.report(nfr=[req])
        self.assertEqual(("已承接", "待核实"), (result["responsibility_coverage"], result["conformity"]))
        self.assertIn("SCN-SEAL#dispatch", result["unknown_boundaries"])
        dispatch = result["requirements"]["SCN-SEAL#dispatch"]
        self.assertEqual("已承接", dispatch["responsibility_coverage"])
        self.assertEqual({"SYS-PAY", "SYS-FF"}, {row["system"] for row in dispatch["contributions"]})


class Impact(unittest.TestCase):
    declare = controls.Controls.declare
    place = controls.Controls.place
    archive = controls.Controls.archive

    def setUp(self):
        controls.Controls.setUp(self)
        controls.Controls.rule(self, "SR-CHECK", {"BR-REFUND": "第1条"},
                               owner="风控组", decision="修订判断", evidence="发布记录R1")
        self.fx.place([r for r in controls.delivery.base.federation.SAMPLES
                       if r[0] in ("DD", "DS", "ENT", "BC", "EVT")])
        self.fx.place([("UC", "UC-NOTIFY", "product", "system", None)])
        grant = dict(role="RR-AGENT", function="UC-FF", operation="复核", scope="CN", forbid_self=True)
        reviews = [dict(baseline="R1", source=src, consumer=dst, status=status, basis=proof,
                        scope=dict(region="CN")) for src, dst, status, proof in [
            ("UC-FF", "ENT-PARCEL", "no_impact", "凭证结构不变"),
            ("ENT-PARCEL", "EVT-SCHEDULED", "verify_only", "验证发送条件"),
            ("EVT-SCHEDULED", "UC-NOTIFY", "verify_only", "退款通知回归"),
            ("UC-NOTIFY", "UC-FF", "verify_only", "回执"),
            ("UC-FF", "UC-NOTIFY", "no_impact", "")]]
        self.fx.place([("SYS", "SYS-FF", "application", "system", None)],
                      rels={"SYS-FF": "- implements_to: PD-RETURN\n"},
                      extras={"SYS-FF": dict(authorization_scope=json.dumps([grant]),
                                             quality_requirements=json.dumps(dict(impact_reviews=reviews)))})

    def query(self, day="2026-07-01", baseline="R1"):
        from modules.knowledge.federation.coverage_impact import impact
        return impact(self.biz, self.systems, "BR-REFUND", baseline=baseline, day=day,
                      amount=4000, scope=dict(region="CN"))

    def test_consumers(self):
        result = self.query()
        hits = result["consumers"]
        self.assertEqual("R1", result["baseline"])
        self.assertTrue({"ACT-AUDIT", "RR-AGENT", "SYS-FF", "SR-CHECK", "UC-FF", controls.API,
                         "ENT-PARCEL", "EVT-SCHEDULED", "UC-NOTIFY"} <= hits.keys())
        self.assertEqual("复核", hits["SYS-FF"]["permissions"][0]["operation"])
        self.assertEqual("人工复核规程", hits["ACT-AUDIT"]["restriction"])
        for key, expected in [("SR-CHECK", "modify"), ("UC-NOTIFY", "verify_only"),
                              ("ENT-PARCEL", "no_impact"), ("RR-AGENT", "unverified")]:
            self.assertEqual(expected, hits[key]["status"])
        self.assertNotIn("UC-NOTIFY", self.query(baseline="R2")["consumers"])
        self.archive("SYS-FF", self.home)
        self.assertEqual(hits, self.query()["consumers"])

    def test_difference(self):
        before = self.query("2026-06-30")
        self.assertEqual(5000, before["policy"]["threshold"])
        self.assertFalse(before["differences"])
        after = self.query()
        self.assertEqual(3000, after["policy"]["threshold"])
        diff = after["differences"]["SR-CHECK"]
        self.assertEqual((False, True, "风控组", "修订判断", "发布记录R1"),
                         tuple(diff[k] for k in ("actual", "required", "owner", "decision", "evidence")))
        missing = self.home.parent / "missing" / "docs"
        self.systems.append(missing)
        partial = self.query()
        self.assertIn(str(missing.resolve()), partial["unknown_boundaries"])
        self.assertEqual(after["differences"], partial["differences"])
        self.assertIn(str(self.biz.resolve()), partial["read_coverage"])
        self.assertIn(str(missing.resolve()), partial["source_libraries"])

    def test_visible_differences_are_read_only(self):
        from modules.knowledge.federation.coverage_impact import impact

        def snapshot():
            return {p: p.read_bytes() for root in self.fx.roots.values()
                    for p in root.rglob("*") if p.is_file()}

        before = snapshot()
        for visible, expected in [([self.biz], set()), ([self.biz, self.home / "docs"], {"SR-CHECK"})]:
            result = impact(self.biz, self.systems, "BR-REFUND", baseline="R1", day="2026-07-01",
                            amount=4000, scope=dict(region="CN"), visible_roots=visible)
            self.assertEqual(expected, set(result["differences"]))
            self.assertIn("restricted", result["unknown_boundaries"])
            self.assertNotIn(str(self.systems[-1]), str(result))
            self.assertNotIn(controls.API, str(result))
            if not expected:
                for private in ("SR-CHECK", "风控组", "发布记录R1", str(self.home)):
                    self.assertNotIn(private, str(result))
        self.assertEqual(before, snapshot())

    def test_missing_entry_library(self):
        application = self.systems[-1]
        self.systems[-1] = application.with_name("unavailable")
        result = self.query()
        self.assertEqual("unverified", result["consumers"][controls.API]["status"])
        self.assertIn(controls.API, result["unknown_boundaries"])
        self.assertNotIn(str(application.resolve()), result["read_coverage"])
        self.assertEqual(3000, result["policy"]["threshold"])
        with self.subTest("规则影响"):
            self.assertEqual("modify", result["consumers"]["SR-CHECK"]["status"])
        with self.subTest("差异与治理责任"):
            self.assertIn("SR-CHECK", result["differences"])
            diff = result["differences"]["SR-CHECK"]
            self.assertEqual((False, True, "风控组", "修订判断", "发布记录R1"),
                             tuple(diff[k] for k in ("actual", "required", "owner", "decision", "evidence")))
