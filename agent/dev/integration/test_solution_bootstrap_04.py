"""AC02、AC03 在企业主定义上检查正式建库与阶段履责。"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_value_responsibility_03 as value  # noqa: E402


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        self.flow = value.ValueResponsibilityTests()
        self.addCleanup(self.flow.doCleanups)
        self.flow.setUp()
        self.fx = self.flow.fx
        self.root = self.fx.roots["enterprise"]
        self.stage = dict(id="review", required_ec=["EC-SETTLE"], service_scope="国内", handoff="转清算")
        self.flow.place("VS-ORDER", dict(self.flow.domestic, stages=json.dumps([self.stage])))
        self.row = dict(ec="EC-SETTLE", role="主责", organization="清算组",
                        scope="国内", service_users="买家", requirement="当日到账")
        self.bs = dict(responsibility_org="共享中心", service_scope="国内退款", effective_standard="退款规范",
                       ec_assignments=json.dumps([self.row]))
        self.put("BS-OTHER")

    def put(self, eid, **fields):
        self.fx.place([(eid.split("-")[0], eid, "business", "enterprise", None)], extras={eid: fields})

    def check(self, **fields):
        from modules.knowledge.ontology.query.solution_bootstrap import check
        self.put("BS-LOGISTICS", **fields)
        return check(self.root, "BS-LOGISTICS")

    def test_domains_from_capabilities(self):
        for ec, domain in (("EC-A", "BD-ORDER"), ("EC-B", "BSD-ORDER-L1"), ("EC-C", "BSD-ORDER-L2")):
            self.fx.place([("EC", ec, "business", "enterprise", None)],
                          rels={ec: f"- maps_to: {domain}\n"})
        rows = [self.row, dict(self.row, ec="EC-A", role="协同"),
                dict(self.row, ec="EC-B", role="协同"), dict(self.row, ec="EC-C", role="使用")]
        stage = dict(self.stage, required_ec=["EC-SETTLE", "EC-A", "EC-B", "EC-C"])
        self.flow.place("VS-ORDER", dict(self.flow.domestic, stages=json.dumps([stage])))
        fields = dict(self.bs, ec_assignments=json.dumps(rows))
        self.assertEqual("FAIL", self.check(**fields)["status"])
        self.put("BS-OTHER", **dict(self.bs, ec_assignments=json.dumps([
            dict(self.row, ec=ec) for ec in ("EC-A", "EC-B", "EC-C")])))
        result = self.check(**fields)
        self.assertEqual("PASS", result["status"], result)
        self.assertEqual({"primary": ["BSD-ORDER-L1"], "collaborators": ["BD-ORDER", "BSD-ORDER-L1"],
                          "usage": ["BSD-ORDER-L2"], "assumed": ["BD-ORDER", "BSD-ORDER-L1"]},
                         result["domains"])

    def test_enterprise_solution_examples(self):
        from modules.knowledge.ontology.query.solution_bootstrap import check, responsibility
        from tempfile import TemporaryDirectory
        from shutil import copytree

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".docsconfig").write_text("KNOWLEDGE_TYPE=enterprise\nDOC_DIR=docs\n")
            copytree(Path(__file__).resolve().parents[3] / "enterprise/knowledge/business",
                     root / "docs/knowledge/business")
            for bs, owner in (("BS-EXAMPLE", "交易中心"), ("BS-FULFILLMENT", "履约中心"),
                              ("BS-LOGISTICS", "物流中心"), ("BS-TECH", "平台中心")):
                result = check(root, bs)
                self.assertEqual("PASS", result["status"], result)
                self.assertEqual(owner, result["responsibility_org"])
            result = responsibility(root, "EC-DELIVERY", "VS-PURCHASE", "deliver")
            self.assertEqual("PASS", result["status"])
            self.assertEqual(["BS-FULFILLMENT"], [r["bs"] for r in result["primary"]])
            self.assertCountEqual(["BS-LOGISTICS", "BS-TECH"], [r["bs"] for r in result["collaborators"]])
            self.assertEqual(["BS-EXAMPLE"], [r["bs"] for r in result["excluded_users"]])

    def test_minimal(self):
        from modules.knowledge.ontology.query.solution_bootstrap import check
        for root in (None, self.fx.roots["business"]):
            self.assertIn("缺少企业库", check(root, "BS-LOGISTICS")["missing"])
        for key, reason in (("responsibility_org", "缺少 BS 主责组织"), ("service_scope", "缺少目标范围"),
                            ("effective_standard", "缺少有效企业标准"), ("ec_assignments", "缺少能力分配")):
            result = self.check(**{k: v for k, v in self.bs.items() if k != key})
            self.assertIn(reason, result["missing"])
            self.assertEqual("FAIL", result["status"])
        self.assertEqual("PASS", self.check(**self.bs)["status"])

    def test_applicable_evidence(self):
        for change, reason in (({"domain": "BSD-UNKNOWN-L2"}, "领域"), ({"ec": "EC-UNKNOWN"}, "能力分配"),
                               ({"requirement": ""}, "能力分配"), ({"vss": "VS-ORDER#absent"}, "阶段")):
            with self.subTest(change=change):
                result = self.check(**dict(self.bs, ec_assignments=json.dumps([dict(self.row, **change)])))
                self.assertIn(reason, str(result["missing"]))
        self.flow.place("VS-ORDER", dict(self.flow.domestic, stages=json.dumps([dict(self.stage, handoff="")])))
        self.assertIn("缺少交接", self.check(**self.bs)["missing"])

    def test_assignment_needs_separate_owner_before_binding(self):
        fields = {"ec_assignments": self.bs["ec_assignments"]}
        for cli, code, report in self.reports(fields):
            with self.subTest(cli=cli):
                self.assertEqual(1, code)
                self.assertIn("责任组织", str(report))

    def test_binding(self):
        bound = dict(self.bs, library_binding="LIB-REFUND")
        for fields in (dict(bound, library_id="LIB-OTHER"), dict(bound, responsibility_org=["A", "B"])):
            for cli, code, report in self.reports(fields):
                with self.subTest(cli=cli):
                    self.assertEqual(1, code)
                    self.assertIn("必须唯一", str(report))
        for cli, code, report in self.reports(bound):
            with self.subTest(cli=cli):
                self.assertIn(code, (0, 2), str(report)[-900:])
        self.assertTrue(self.check(**bound)["shared_without_bu_allowed"])
        self.put("BS-OTHER", **bound)
        self.assertIn("LIB-REFUND", str(self.check(**bound)["missing"]))

    def reports(self, fields):
        self.put("BS-LOGISTICS", **fields)
        return self.flow.case.reports("enterprise")

    def test_reorganization(self):
        from modules.knowledge.instance import document
        from modules.knowledge.ontology.model.profile import parse_ontology_profile, render_ontology_profile
        from modules.knowledge.ontology.query.solution_bootstrap import check

        self.put("BD-PAY")
        self.put("BU-PAY")
        rows = [self.row, dict(self.row, role="协同", organization="BU-PAY")]
        bound = dict(self.bs, library_binding="LIB-REFUND", applies_to_bu=["BU-RETAIL", "BU-PAY"],
                     ec_assignments=json.dumps(rows))
        before = self.check(**bound)
        self.assertEqual("PASS", before["status"])
        relative = str(self.fx.paths["BS-LOGISTICS"].relative_to(self.root))
        baseline, raw = document.snapshot(self.root, relative)
        profile = parse_ontology_profile(raw.decode().replace("共享中心", "新共享中心"))
        body = raw.decode().split("---\n", 2)[2]
        preview = document.preview_body(raw.decode(), 0, len(raw) - len(body.encode()),
                                        render_ontology_profile(profile))
        document.apply_preview(self.root, relative, preview, baseline)
        after = check(self.root, "BS-LOGISTICS")
        self.assertEqual(dict(before, responsibility_org="新共享中心"), after)
        self.assertEqual("LIB-REFUND", after["library"])
        self.assertEqual(rows, after["allocations"])
        self.assertCountEqual(["BU-RETAIL", "BU-PAY"], after["participating_bus"])
        for cli, code, report in self.flow.case.reports("enterprise"):
            self.assertIn(code, (0, 2), cli + str(report)[-500:])

    def test_stage_responsibility(self):
        from modules.knowledge.ontology.query.solution_bootstrap import responsibility

        def assign(bs, **change):
            self.put(bs, **dict(self.bs, ec_assignments=json.dumps([dict(self.row, **change)])))

        def holders(stream, stage="review"):
            result = responsibility(self.root, "EC-SETTLE", stream, stage)
            self.assertEqual("PASS", result["status"])
            return {(row["bs"], row["organization"], row["role"])
                    for group in ("primary", "collaborators") for row in result[group]}

        self.flow.place("VS-CROSS", dict(end_to_end_owner="跨境组", stages=json.dumps([
            dict(self.stage, service_scope="跨境"), dict(self.stage, id="retry", service_scope="跨境")])))
        assign("BS-LOGISTICS")
        assign("BS-CROSS", scope="跨境", organization="海外组", vss="VS-CROSS#review")
        assign("BS-RETRY", scope="跨境", organization="重试组", vss="VS-CROSS#retry")
        assign("BS-SUPPORT", role="协同", organization="BU-RETAIL")
        assign("BS-USER", role="使用", organization="客服")
        self.assertEqual({("BS-LOGISTICS", "清算组", "主责"), ("BS-SUPPORT", "BU-RETAIL", "协同")},
                         holders("VS-ORDER"))
        self.assertEqual({("BS-CROSS", "海外组", "主责")}, holders("VS-CROSS"))
        self.assertEqual({("BS-RETRY", "重试组", "主责")}, holders("VS-CROSS", "retry"))

    def test_ambiguous_scope(self):
        from modules.knowledge.ontology.query.solution_bootstrap import responsibility
        self.put("BS-LOGISTICS", **self.bs)
        self.put("BS-OTHER", **self.bs)
        result = responsibility(self.root, "EC-SETTLE", "VS-ORDER", "review")
        self.assertEqual("UNVERIFIED", result["status"])
        self.assertFalse(result["primary"])
        self.assertCountEqual(["BS-LOGISTICS", "BS-OTHER"],
                              [r["bs"] for r in result["unknown_scope_candidates"]])
        self.assertIn("VSS", str(result["gaps"]))

    def test_usage_and_invalid_evidence(self):
        for row in (dict(self.row, role="使用"), dict(self.row, domain=[]), dict(self.row, bs="BS-OTHER")):
            with self.subTest(row=row):
                result = self.check(**dict(self.bs, ec_assignments=json.dumps([row])))
                self.assertEqual("FAIL", result["status"])
        self.assertEqual("FAIL", self.check(**dict(self.bs, ec_assignments="bad"))["status"])

    def test_legacy_does_not_supply_assignments(self):
        from modules.knowledge.ontology.query.solution_bootstrap import responsibility
        self.put("BS-LOGISTICS", **self.bs)
        path = self.fx.paths["BS-LOGISTICS"]
        raw = path.read_text()
        for version in ("  model_version: v1\n", ""):
            path.write_text(raw.replace("  model_version: v2\n", version))
            result = responsibility(self.root, "EC-SETTLE", "VS-ORDER", "review")
            self.assertFalse(result["primary"])
            self.assertEqual("UNVERIFIED", result["status"])

    def test_formal_missing_evidence(self):
        fields = dict(self.bs, library_binding="LIB-REFUND",
                      ec_assignments=json.dumps([dict(self.row, domain="BD-UNKNOWN")]))
        self.flow.place("VS-ORDER", dict(self.flow.domestic, stages=json.dumps([dict(self.stage, handoff="")])))
        for cli, code, report in self.reports(fields):
            with self.subTest(cli=cli):
                self.assertEqual(1, code)
                self.assertIn("分配不得重复登记责任领域 BD-UNKNOWN", str(report))
                self.assertIn("缺少交接", str(report))
                self.assertNotIn("BS 唯一建库绑定可核实", str(report))

    def test_duplicate_stage_cannot_prove_handoff(self):
        self.flow.place("VS-ORDER", dict(self.flow.domestic, stages=json.dumps([self.stage, self.stage])))
        result = self.check(**self.bs)
        self.assertEqual("FAIL", result["status"])
        self.assertIn("VS-ORDER#review", str(result["missing"]))

    def test_overlap_blocks_binding_until_stage_disambiguation(self):
        self.flow.place("VS-ORDER", dict(self.flow.domestic, stages=json.dumps([
            self.stage, dict(self.stage, id="retry")])))
        self.put("BS-OTHER", **self.bs)
        bound = dict(self.bs, library_binding="LIB-REFUND", ec_assignments=json.dumps([
            dict(self.row, vss="VS-ORDER#review")]))
        result = self.check(**bound)
        self.assertEqual("FAIL", result["status"])
        for detail in ("冲突", "BS-OTHER", "BS-LOGISTICS", "VS-ORDER#review"):
            self.assertIn(detail, str(result["missing"]))
        for cli, code, report in self.reports(bound):
            self.assertEqual(1, code, cli)
            self.assertIn("主责范围冲突", str(report))
        self.put("BS-OTHER", **dict(self.bs, ec_assignments=json.dumps([
            dict(self.row, vss="VS-ORDER#retry")])))
        self.assertEqual("PASS", self.check(**bound)["status"])

    def test_usage_requires_verified_stage_coverage_for_gap(self):
        from modules.knowledge.ontology.query.solution_bootstrap import responsibility

        self.fx.place([("EC", "EC-A", "business", "enterprise", None)],
                      rels={"EC-A": "- maps_to: BD-ORDER\n"})
        stage = dict(self.stage, required_ec=["EC-SETTLE", "EC-A"])
        fields = dict(self.bs, ec_assignments=json.dumps([self.row, dict(self.row, ec="EC-A", role="使用")]))
        for coverage, status, reason in (
                ({}, "UNVERIFIED", "待核实"),
                ({"authorized": True}, "UNVERIFIED", "待核实"),
                ({"complete": True}, "UNVERIFIED", "待核实"),
                ({"authorized": True, "complete": True}, "FAIL", "分配缺口")):
            stage["assignment_coverage"] = coverage
            self.flow.place("VS-ORDER", dict(self.flow.domestic, stages=json.dumps([stage])))
            result = self.check(**fields)
            self.assertEqual("FAIL", result["status"])
            self.assertIn(reason, str(result["missing"]))
            lookup = responsibility(self.root, "EC-A", "VS-ORDER", "review")
            self.assertEqual(status, lookup["status"])
            self.assertIn(reason, str(lookup["gaps"]))
            self.assertFalse(lookup["primary"])
            self.assertEqual(["BS-LOGISTICS"], [r["bs"] for r in lookup["excluded_users"]])
        self.put("BS-OTHER", **dict(self.bs, ec_assignments=json.dumps([dict(self.row, ec="EC-A")])))
        self.assertEqual("PASS", self.check(**fields)["status"])

    def test_non_core_stage_exemption_is_revocable(self):
        self.fx.place([("EC", "EC-A", "business", "enterprise", None)],
                      rels={"EC-A": "- maps_to: BD-ORDER\n"})
        self.fx.place([("BD", "BD-ORDER", "business", "enterprise", None)],
                      rels={"BD-ORDER": "- children: BSD-ORDER-L1\n- mapped_by: EC-A\n"})
        extra = dict(self.row, ec="EC-A", core=False, stage_not_applicable_reason="仅供内部培训")
        fields = dict(self.bs, library_binding="LIB-REFUND")
        fields["ec_assignments"] = json.dumps([self.row, extra])
        self.assertEqual("PASS", self.check(**fields)["status"])
        for cli, code, report in self.reports(fields):
            self.assertIn(code, (0, 2), cli + str(report)[-500:])
        extra["stage_not_applicable_reason"] = " "
        fields["ec_assignments"] = json.dumps([self.row, extra])
        self.assertIn("待核实", str(self.check(**fields)["missing"]))
        for cli, code, report in self.reports(fields):
            self.assertEqual(1, code, cli)
            self.assertIn("缺少适用阶段 EC-A", str(report))

    def test_reserve_ec_and_exempt_assignment_cannot_replace_core(self):
        self.fx.place([("EC", "EC-A", "business", "enterprise", None)],
                      rels={"EC-A": "- maps_to: BD-ORDER\n"})
        self.assertEqual("PASS", self.check(**self.bs)["status"])
        reserve = dict(self.row, ec="EC-A", core=False, stage_not_applicable_reason="仅供培训")
        result = self.check(**dict(self.bs, ec_assignments=json.dumps([reserve])))
        self.assertIn("缺少核心能力分配", result["missing"])
        stage = dict(self.stage, required_ec=["EC-SETTLE", "EC-A"])
        self.flow.place("VS-ORDER", dict(self.flow.domestic, stages=json.dumps([stage])))
        self.assertIn("EC-A", str(self.check(**self.bs)["missing"]))
        self.put("BS-OTHER", **dict(self.bs, ec_assignments=json.dumps([dict(self.row, ec="EC-A")])))
        self.assertEqual("PASS", self.check(**self.bs)["status"])

    def test_incomplete_primary_evidence_is_not_a_confirmed_gap(self):
        from modules.knowledge.ontology.query.solution_bootstrap import responsibility

        stage = dict(self.stage, assignment_coverage={"authorized": True, "complete": True})
        self.flow.place("VS-ORDER", dict(self.flow.domestic, stages=json.dumps([stage])))
        self.put("BS-OTHER", **dict(self.bs, ec_assignments=json.dumps([dict(self.row, requirement="")])))
        result = responsibility(self.root, "EC-SETTLE", "VS-ORDER", "review")
        self.assertEqual("UNVERIFIED", result["status"])
        self.assertIn("BS-OTHER", str(result["unknown_scope_candidates"]))
        self.assertNotIn("分配缺口", str(result["gaps"]))
        self.assertIn("待核实", str(self.check(**self.bs)["missing"]))

    def test_non_core_stage_does_not_expand_required_assignments(self):
        from modules.knowledge.ontology.query.solution_bootstrap import responsibility

        for ec in ("EC-B", "EC-C"):
            self.fx.place([("EC", ec, "business", "enterprise", None)],
                          rels={ec: "- maps_to: BD-ORDER\n"})
        extra = dict(self.stage, id="training", required_ec=["EC-B", "EC-C"])
        self.flow.place("VS-ORDER", dict(self.flow.domestic, stages=json.dumps([self.stage, extra])))
        row = dict(self.row, ec="EC-B", core=False)

        def check_rows():
            return self.check(**dict(self.bs, ec_assignments=json.dumps([self.row, row])))

        result = check_rows()
        self.assertEqual("PASS", result["status"], result["missing"])
        self.assertEqual("UNVERIFIED", responsibility(self.root, "EC-C", "VS-ORDER", "training")["status"])
        row["core"] = True
        self.assertIn("EC-C", str(check_rows()["missing"]))
        row.update(core=False, role="使用")
        self.assertEqual(["EC-B VSS VS-ORDER#training 主责待核实"], check_rows()["missing"])
        row["role"] = "主责"
        self.flow.place("VS-ORDER", dict(self.flow.domestic, stages=json.dumps([self.stage])))
        self.assertIn("缺少适用阶段 EC-B，待核实", check_rows()["missing"])

    def test_second_stage_scope_cannot_hide_missing_handoff(self):
        from modules.knowledge.ontology.query.solution_bootstrap import responsibility

        extra = dict(self.stage, id="retry", handoff="")
        bound = dict(self.bs, library_binding="LIB-REFUND")

        def place_stages():
            self.flow.place("VS-ORDER", dict(self.flow.domestic, stages=json.dumps([self.stage, extra])))

        place_stages()
        self.assertIn("缺少交接", self.check(**bound)["missing"])
        del extra["service_scope"]
        place_stages()
        with self.assertRaisesRegex(ValueError, "VS-ORDER#retry 缺少服务范围"):
            responsibility(self.root, "EC-SETTLE", "VS-ORDER", "retry")
        result = self.check(**bound)
        self.assertEqual("FAIL", result["status"])
        self.assertIn("VS-ORDER#retry 缺少服务范围", str(result["missing"]))
        self.assertIn("待核实", str(result["missing"]))
        for cli, code, report in self.reports(bound):
            self.assertEqual(1, code, cli)
            self.assertIn("VS-ORDER#retry 缺少服务范围", str(report))
        pinned = dict(bound, ec_assignments=json.dumps([dict(self.row, vss="VS-ORDER#review")]))
        self.assertEqual("PASS", self.check(**pinned)["status"])
        extra["service_scope"] = "跨境"
        place_stages()
        self.assertEqual("PASS", self.check(**bound)["status"])
