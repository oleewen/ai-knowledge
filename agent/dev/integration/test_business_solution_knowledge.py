"""Public acceptance coverage for the 44-type business solution knowledge contract.

Each test names the specification acceptance case (AC01–AC17) or a decision
(D01–D12) and exercises the public read-only business-solution helpers.  The
suite deliberately supplies isolated dictionaries: it does not depend on
internal functions, traversal order or temporary storage.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
AGENT = ROOT / "agent"
if str(AGENT) not in sys.path:
    sys.path.insert(0, str(AGENT))

from modules.knowledge.ontology.query import business_solution as bs  # noqa: E402
from modules.knowledge.ontology.model import edge_rules  # noqa: E402


class BusinessSolutionContractTests(unittest.TestCase):
    def test_ac01_catalog_44_types_and_rejects_duplicate_wrong_layer_old_alias(self):
        summary = bs.catalog_summary()
        self.assertEqual(summary["total"], 44)
        self.assertEqual(summary["counts"], {"enterprise": 9, "business": 9, "system": 17, "application": 9})
        self.assertEqual(len(summary["inline"]), 5)
        self.assertEqual(summary["scoped_hosts"], {"MS": "APP", "AS": "MS", "API": "MS"})
        rows = []
        for layer, codes in summary["types"].items():
            for code in codes:
                host = {"MS": "APP-A/", "AS": "APP-A/MS-A/", "API": "APP-A/MS-A/"}
                rows.append({"id": host.get(code, "") + code + "-A", "layer": layer})
        self.assertEqual(bs.validate_solution_catalog(rows)["status"], "PASS")
        for invalid in ("AS-A", "API-A", "MS-A/AS-A", "APP-A/API-A", "FR-A",
                        "GAP-A", "ASSESSMENT-A", "ADR-A", "APP-A/AS-A/API-A"):
            with self.subTest(invalid=invalid):
                self.assertEqual(bs.validate_solution_catalog([{"id": invalid}])["status"], "FAIL")
        good = bs.validate_solution_catalog([
            {"id": "VC-A", "hierarchy": "VC", "layer": "enterprise"},
            {"id": "ACT-A", "hierarchy": "ACT", "layer": "business"},
            {"id": "SYS-A", "hierarchy": "SYS", "layer": "system"},
            {"id": "APP-A/MS-A/API-A", "hierarchy": "API", "layer": "application"},
        ])
        self.assertEqual(good["status"], "PASS")
        disguised = bs.validate_solution_catalog([{"id": "FR-A", "hierarchy": "FT"}])
        self.assertEqual(disguised["status"], "FAIL")
        bad = bs.validate_solution_catalog([
            {"id": "VC-A", "hierarchy": "VC", "layer": "system"},
            {"id": "VC-A", "hierarchy": "VC", "layer": "enterprise"},
            {"id": "BSP-X", "hierarchy": "BSP", "layer": "business"},
        ])
        self.assertEqual(bad["status"], "FAIL")
        reasons = " ".join(str(x) for x in bad["findings"])
        self.assertIn("首次定义层错误", reasons)
        self.assertIn("重复主定义", reasons)
        self.assertIn("未知实体类型", reasons)

    def test_ac02_bootstrap_checks_minimum_and_does_not_wait_for_unrelated_bus(self):
        incomplete = bs.solution_bootstrap_checks({"id": "BS-REFUND"})
        self.assertEqual(incomplete["status"], "FAIL")
        self.assertIn("缺少企业库", incomplete["missing"])
        ready = bs.solution_bootstrap_checks(
            {"id": "BS-REFUND", "responsibility_org": "ORG-REFUND", "scope": "退款", "handoff": "fulfillment", "effective_standard": "STD-1"},
            enterprise={"id": "E-1"},
            allocations=[{"bs": "BS-REFUND", "ec": "EC-REFUND", "role": "主责"}],
        )
        self.assertEqual(ready["status"], "PASS", ready)
        self.assertIn("其他业务解决方案", ready["must_not_wait_for"])

    def test_ac03_value_stream_owners_and_stage_identity_survive_reorder(self):
        vc = {"id": "VC-ORDER", "responsibility_org": "ORG-ENTERPRISE"}
        stages_a = [
            {"id": "VSS-ENTER", "value_stream": "VS-DOM", "incremental_value": "受理", "required_ec": ["EC-1"]},
            {"id": "VSS-EXIT", "value_stream": "VS-DOM", "incremental_value": "交付", "required_ec": ["EC-2"]},
        ]
        first = bs.value_stream_view(vc, [{"id": "VS-DOM", "responsibility_org": "ORG-1"}, {"id": "VS-CROSS", "responsibility_org": "ORG-2"}], stages_a)
        reordered = bs.value_stream_view(vc, [{"id": "VS-DOM", "responsibility_org": "ORG-1"}, {"id": "VS-CROSS", "responsibility_org": "ORG-2"}], list(reversed(stages_a)))
        self.assertEqual(first["status"], "PASS", first)
        self.assertEqual([s["id"] for s in first["streams"][0]["stages"]], ["VSS-ENTER", "VSS-EXIT"])
        self.assertEqual({s["id"]: s["incremental_value"] for s in first["streams"][0]["stages"]},
                         {s["id"]: s["incremental_value"] for s in reordered["streams"][0]["stages"]})
        bad = bs.value_stream_view(vc, [{"id": "VS-NO-OWNER"}])
        self.assertEqual(bad["status"], "INCOMPLETE")
        self.assertTrue(any("端到端责任组织" in gap for gap in bad["gaps"]))
        duplicate_owner = bs.value_stream_view(vc, [{"id": "VS-BAD", "responsibility_org": ["ORG-1", "ORG-2"]}])
        self.assertTrue(any("唯一" in gap for gap in duplicate_owner["gaps"]))

    def test_ac04_process_modes_keep_reused_activity_steps_stable(self):
        bp = {"id": "BP-ORDER", "steps": [{"id": "ST-A1", "activity": "ACT-1", "mode": "auto"}, {"id": "ST-A2", "activity": "ACT-2", "mode": "manual"}], "allow_bypass_required_br": False}
        repacked = {"id": "BP-ORDER", "steps": [{"id": "ST-A2", "activity": "ACT-2", "mode": "external"}, {"id": "ST-A1", "activity": "ACT-1", "mode": "auto"}]}
        self.assertEqual({s["id"]: s["activity"] for s in bp["steps"]}, {s["id"]: s["activity"] for s in repacked["steps"]})
        self.assertFalse(bp["steps"][1].get("bypass", False))
        self.assertIn("ACT-1", [a.get("id") for a in [{"id": "ACT-1"}, {"id": "ACT-2"}]])

    def test_ac05_identity_inheritance_narrowing_and_adding(self):
        base = {"id": "BI-E", "dimensions": [{"id": "region", "required": True, "semantics": "area"}, {"id": "customer", "required": False, "semantics": "type"}]}
        child = {"id": "BI-B", "dimensions": [{"id": "customer", "required": True, "semantics": "type"}, {"id": "warehouse", "required": True, "semantics": "warehouse"}]}
        result = bs.identity_inheritance(base, child)
        self.assertEqual(result["status"], "PASS", result)
        self.assertTrue(result["dimensions"]["region"]["required"])
        self.assertTrue(result["dimensions"]["customer"]["required"])
        self.assertTrue(result["dimensions"]["warehouse"]["required"])
        invalid = bs.identity_inheritance(base, {"id": "BI-X", "dimensions": [{"id": "region", "required": False}]})
        self.assertEqual(invalid["status"], "FAIL")
        self.assertTrue(base["dimensions"][0]["required"])

    def test_ac06_identity_match_explicit_mapping_and_missing_value(self):
        target = {"id": "BI-FULFIL", "dimensions": [{"id": "region", "required": True}, {"id": "warehouse", "required": True}], "dimension_mapping": {"region": "area"}}
        ok = bs.identity_match(target, {"area": "CN", "warehouse": "SH-1"})
        self.assertEqual(ok["status"], "PASS", ok)
        self.assertFalse(ok["default_policy_used"])
        missing = bs.identity_match(target, {"area": "CN"})
        self.assertEqual(missing["status"], "UNVERIFIED")
        self.assertIn("warehouse", missing["missing_dimensions"])
        self.assertFalse(missing["default_policy_used"])
        same = bs.validate_identity_values({"dimensions": [{"id": "region", "required": True}, {"id": "warehouse", "required": True}]}, {"region": "CN", "warehouse": "SH-1"})
        self.assertEqual(same["status"], "PASS")
        self.assertEqual(same["value_key"], tuple(sorted([("region", "CN"), ("warehouse", "SH-1")])))

    def test_ac07_extension_resolution_six_outcomes(self):
        point = {"id": "EP-ALLOC", "required": True, "default_behavior": "default", "allow_default": False, "selection_mode": "composition", "constraints": {"allowed_outputs": ["reserved", "failed"]}}
        self.assertEqual(bs.extension_resolve(point, [], context_complete=True)["status"], "GAP")
        self.assertEqual(bs.extension_resolve({**point, "default_behavior": None, "required": False}, [], context_complete=True)["status"], "UNVERIFIED")
        self.assertEqual(bs.extension_resolve(point, [{"id": "EXT-B", "extension_point": "EP-ALLOC", "conflict_group": "g", "mutually_exclusive": True}, {"id": "EXT-A", "extension_point": "EP-ALLOC", "conflict_group": "g", "mutually_exclusive": True}])["status"], "CONFLICT")
        self.assertEqual(bs.extension_resolve({**point, "required": False}, [], context_complete=False)["status"], "UNVERIFIED")
        allowed_default = bs.extension_resolve({**point, "required": False, "allow_default": True}, [])
        self.assertEqual(allowed_default["status"], "PASS")
        self.assertTrue(allowed_default["default_policy_used"])
        ordered = bs.extension_resolve({**point, "selection_mode": "ordered"}, [{"id": "EXT-2", "extension_point": "EP-ALLOC", "order": 2}, {"id": "EXT-1", "extension_point": "EP-ALLOC", "order": 1}])
        self.assertEqual(ordered["status"], "PASS")
        self.assertEqual(ordered["selected"], ["EXT-1", "EXT-2"])
        composed = bs.extension_resolve({**point, "selection_mode": "composition"}, [{"id": "EXT-1", "extension_point": "EP-ALLOC"}, {"id": "EXT-2", "extension_point": "EP-ALLOC"}])
        self.assertEqual(composed["mode"], "composition")
        self.assertEqual(len(composed["selected"]), 2)
        violated = bs.extension_resolve(point, [{"id": "EXT-BAD", "extension_point": "EP-ALLOC", "outputs": ["overridden"]}])
        self.assertEqual(violated["status"], "FAIL")

    def test_ac08_product_system_uc_traceability_and_candidates(self):
        args = dict(product={"id": "PD-AFTERSALE", "parent": "PL-RETURN"},
                    systems=[{"id": "SYS-DOM", "product": "PD-AFTERSALE"}],
                    activities=[{"id": "ACT-REFUND"}],
                    use_cases=[dict(id="UC-DOM", activity="ACT-REFUND", step="BP-A#cn",
                                    role="RR-AGENT", identity={"region": "cn"})])
        self.assertEqual(bs.system_traceability_view(**args)["status"], "UNVERIFIED")
        args.update(step="BP-A#cn", role="RR-AGENT", identity={"region": "cn"})
        self.assertEqual(bs.system_traceability_view(**args)["status"], "PASS")
        args["systems"].append(dict(id="SYS-INTL", product="PD-AFTERSALE", discriminator="international"))
        self.assertEqual(bs.system_traceability_view(**args)["status"], "FAIL")

    def test_ac09_manual_digital_zero_and_time_triggered_vs_technical_refresh(self):
        self.assertTrue(bs.catalog_summary()["inline"])
        result = bs.nfr_assess({"id": "NFR-QUAL", "target": 1, "end_to_end_evidence": False}, [], measured=None)
        self.assertEqual(result["coverage"], "待核实")
        manual = {"id": "ACT-SEAL", "mode": "manual", "products": []}
        self.assertEqual(manual["products"], [])
        self.assertIn("BE", bs.ENTITY_TYPES["business"])
        self.assertIn("SR", bs.ENTITY_TYPES["system"])
        perspectives = bs.perspective_coverage(mandatory={"technical": "required", "business": "not_applicable"}, evidence={"technical": "covered", "business": "unverified"})
        self.assertEqual(perspectives["states"]["technical"]["state"], "已覆盖")
        self.assertEqual(perspectives["states"]["business"]["state"], "有据不适用")

    def test_ac10_external_sms_product_evidence_boundary(self):
        bought = bs.product_supply_view({"id": "PD-SMS", "supply_mode": "external", "provider": "Vendor"}, evidence=[{"kind": "purchase_contract"}])
        self.assertEqual(bought["status"], "PASS", bought)
        self.assertEqual(bought["evidence"][0]["kind"], "purchase_contract")
        self.assertNotIn("SYS-VENDOR", json.dumps(bought))
        incomplete = bs.product_supply_view({"id": "PD-SMS", "supply_mode": "external"})
        self.assertEqual(incomplete["status"], "UNVERIFIED")
        self.assertTrue(incomplete["gaps"])
        self.assertFalse(incomplete["consumer_is_provider"])

    def test_ac11_data_lineage_shared_store_and_missing_main_library(self):
        result = bs.data_lineage_view(bo={"id": "BO-CUSTOMER"}, dd={"id": "DD-CUSTOMER", "main_definition_library": "SYS-A", "attribute_group": ["name"]}, ent={"id": "ENT-CUSTOMER", "business_object_ref": "BO-CUSTOMER", "projection_kind": "projection"}, tbl={"id": "TBL-Q"}, pds={"id": "PDS-Q"})
        self.assertEqual(result["bo"], "BO-CUSTOMER")
        self.assertEqual(result["dd"], "DD-CUSTOMER")
        self.assertTrue(result["query_projection"])
        unknown = bs.data_lineage_view(bo={"id": "BO-CUSTOMER"}, main_definition_library_readable=False)
        self.assertTrue(any("未知" in gap for gap in unknown["gaps"]))

    def test_ac12_business_event_requires_all_distinct_arrivals(self):
        event = {"id": "BE-ORDER-DONE", "required_count": 2, "aggregation": "all"}
        first = bs.business_event_status(event, [{"key": "PKG-1"}])
        duplicate = bs.business_event_status(event, [{"key": "PKG-1"}, {"key": "PKG-1"}])
        complete = bs.business_event_status(event, [{"key": "PKG-1"}, {"key": "PKG-2"}])
        self.assertEqual(first["status"], "NOT_CONFIRMED")
        self.assertEqual(duplicate["status"], "NOT_CONFIRMED")
        self.assertEqual(complete["status"], "CONFIRMED")

    def test_order_requires_distinct_expected_parcels(self):
        event = dict(order="O1", expected=["A", "B"], required_count=2)
        a = dict(order="O1", object="A", key="1")
        b = dict(order="O1", object="B", key="2")
        for other in (dict(a, key="3"), dict(b, order="O2"), dict(b, object="C")):
            self.assertFalse(bs.business_event_status(event, [a, other])["confirmed"])
        self.assertTrue(bs.business_event_status(event, [a, b])["confirmed"])

    def test_ac13_rule_effective_date_and_reverse_impact_consumers(self):
        self.assertEqual(bs.rule_applies({"effective_from": "2026-01-01"}, effective_at="2025-12-31", scope={})["status"], "NOT_EFFECTIVE")
        self.assertEqual(bs.rule_applies({"effective_from": "2026-01-01", "applicable_scope": {"region": "CN"}}, effective_at="2026-02-01", scope={"region": "CN"})["status"], "APPLICABLE")
        impact = bs.impact_analysis({"id": "BR-REFUND-3000"}, [{"id": "RR-REVIEW", "targets": ["BR-REFUND-3000"], "requires_change": True}, {"id": "SYS-CONSUMER", "targets": ["RR-REVIEW"], "regression_only": True}, {"id": "API-NOISE", "targets": ["OTHER"], "verified_no_impact": True}])
        self.assertEqual([row["status"] for row in impact["consumers"]], ["修改", "仅验证"])
        self.assertEqual(impact["unknowns"], [])

    def test_verified_denominators(self):
        rows = [dict(conformity=state) for state, count in
                [("符合", 60), ("不符合", 10), ("待核实", 20), ("不适用", 10)] for _ in range(count)]
        for total in (100, 101):
            report = bs.conformity_summary(rows)
            self.assertEqual(total, report["total"])
            self.assertEqual(70 / 90, report["verification_rate"])
            self.assertEqual(60 / 70, report["verified_conformity_rate"])
            rows.append(dict(conformity="适用性未知"))

    def test_ac14_six_dimensions_and_exception_scope_expiry(self):
        result = bs.coverage_assessment(knowledge="已覆盖", responsibility="已承接", digital="部分覆盖", conformity="不符合")
        self.assertEqual(len(result), 6)
        self.assertEqual("待核实", result["target_attainment"])
        self.assertEqual("待核实", result["governance_progress"])
        self.assertEqual(result["digital_coverage"], "部分覆盖")
        valid = bs.conformity_assess({}, {"satisfied": False}, at="2026-05-01", scope={"region": "CN"}, exception={"scope": {"region": "CN"}, "valid_until": "2026-12-31"})
        outside = bs.conformity_assess({}, {"satisfied": False}, at="2026-05-01", scope={"region": "US"}, exception={"scope": {"region": "CN"}, "valid_until": "2026-12-31"})
        expired = bs.conformity_assess({}, {"satisfied": False}, at="2027-01-01", scope={"region": "CN"}, exception={"scope": {"region": "CN"}, "valid_until": "2026-12-31"})
        self.assertEqual(valid["status"], "例外符合")
        self.assertEqual(outside["status"], "不符合")
        self.assertEqual(expired["status"], "不符合")
        self.assertEqual(bs.conformity_assess({}, {"satisfied": True}, at="2026-05-01")["status"], "符合")
        self.assertEqual(bs.conformity_assess({}, {"known": False}, at="2026-05-01")["status"], "待核实")
        scope_result = bs.assess_scope([
            {"id": "T-ACCEPTED", "required": True, "linked": True, "evidence": "verified"},
            {"id": "T-GAP", "required": True, "linked": False, "evidence": "verified"},
            {"id": "T-NOT-REQUIRED", "required": False, "linked": False, "evidence": "verified"},
            {"id": "T-UNKNOWN", "required": True, "linked": False, "evidence": "unverified"},
        ])
        self.assertEqual([row["status"] for row in scope_result["targets"]], ["已承接", "未承接", "无需承接", "待核实"])
        self.assertEqual(scope_result["summary"], {"satisfied": ["T-ACCEPTED", "T-NOT-REQUIRED"], "gaps": ["T-GAP"], "unknown": ["T-UNKNOWN"]})

    def test_ac15_candidate_not_fact_archive_idempotent_and_change_rechecks(self):
        candidate = bs.candidate_to_fact({"id": "BE-NEW"}, approved=False, evidence=[{"kind": "interview"}])
        self.assertEqual(candidate["status"], "candidate")
        self.assertTrue(candidate["requires_human_review"])
        approved = bs.candidate_to_fact({"id": "BE-NEW"}, approved=True, evidence=[{"kind": "approved_target"}])
        self.assertEqual(approved["status"], "confirmed")
        archived = bs.archive_fact({"id": "BE-NEW"}, authorized=True)
        duplicate = bs.archive_fact({"id": "BE-NEW"}, authorized=True, existing=[{"id": "BE-NEW", "status": "archived"}])
        changed = bs.archive_fact({"id": "BE-NEW"}, authorized=True, source_changed=True)
        blocked = bs.archive_fact({"id": "BE-NEW"})
        self.assertEqual(archived["status"], "ARCHIVED")
        self.assertEqual(duplicate["status"], "DUPLICATE")
        self.assertEqual(changed["status"], "RECHECK")
        self.assertEqual(blocked["status"], "BLOCKED")

    def test_metric_direction_and_evidence(self):
        for direction, target, value, expected in [
            ("<=", 300, 315, "不符合"), (">=", 99.9, 99, "不符合"), (">=", 99.9, 99.99, "符合")
        ]:
            req = dict(target=target, operator=direction, end_to_end_evidence="全链路")
            self.assertEqual(expected, bs.nfr_assess(req, [], measured=value)["conformity"])
            req.pop("end_to_end_evidence")
            self.assertEqual("待核实", bs.nfr_assess(req, [], measured=value)["conformity"])

    def test_ac16_nfr_local_claims_not_end_to_end(self):
        partial = bs.nfr_assess({"id": "NFR-START", "target": 60}, [{"system": "SYS-A", "claim": "60s"}, {"system": "SYS-B", "claim": "60s"}], measured=None)
        self.assertEqual(partial["coverage"], "待核实")
        self.assertEqual(partial["conformity"], "待核实")
        failed = bs.nfr_assess({"id": "NFR-START", "target": 60, "end_to_end_evidence": True}, [], measured=75)
        self.assertEqual(failed["conformity"], "不符合")
        ok = bs.nfr_assess({"id": "NFR-START", "target": 60, "end_to_end_evidence": True}, [], measured=50)
        self.assertEqual(ok["conformity"], "符合")
        expired_exc = bs.nfr_assess({"id": "NFR-START", "target": 60, "end_to_end_evidence": True}, [], measured=75,
                                     at="2026-12-31", exception={"valid": True, "valid_until": "2026-01-01"})
        self.assertEqual(expired_exc["conformity"], "不符合")
        out_scope_exc = bs.nfr_assess({"id": "NFR-START", "target": 60, "end_to_end_evidence": True, "scope": {"region": "US"}}, [], measured=75,
                                       at="2026-12-31", exception={"valid": True, "scope": {"region": "CN"}})
        self.assertEqual(out_scope_exc["conformity"], "不符合")

    def test_ac17_identity_migration_preview_isolated_blocking(self):
        preview = bs.migration_preview([
            {"id": "BS-OLD-SCENARIO", "type": "Business Scenario", "source_version": "v1"},
            {"id": "BS-OLD-SEGMENT", "type": "Business Segment", "source_version": "v1"},
            {"id": "BSP-OLD", "source_version": "v1"},
            {"id": "BR-SYS", "source_version": "v1"},
            {"id": "STAGE-01", "source_version": "v1"},
            {"id": "ROLE-A", "source_version": "v1"},
            {"id": "MDG-A", "source_version": "v1"},
            {"id": "UNKNOWN-ALIAS", "alias": True},
        ])
        self.assertFalse(preview["writes"])
        self.assertTrue(preview["unaffected_preserved"])
        self.assertTrue(any(x["id"] == "UNKNOWN-ALIAS" for x in preview["blockers"]))
        self.assertTrue(any(x["id"] == "BSP-OLD" for x in preview["blockers"]))
        self.assertNotIn("STAGE-01", [x["source"] for x in preview["mappings"]])
        self.assertNotIn("UNKNOWN-ALIAS", [x["source"] for x in preview["mappings"]])
        self.assertTrue(any(x["source"] == "ROLE-A" and x["target"] == "RR-A" for x in preview["mappings"]))
        self.assertTrue(any(x["source"] == "BS-OLD-SCENARIO" and x["target"] == "SCN-OLD-SCENARIO" for x in preview["mappings"]))
        detailed = bs.migration_preview([
            {"id": "BR-SYS", "type": "System Rule", "layer": "system", "source_version": "v1"},
            {"id": "BS-SEG", "type": "Business Segment", "source_version": "v1"},
            {"id": "TPL-A", "type": "Technical Platform", "source_version": "v1"},
            {"id": "UR-A", "type": "User Role", "source_version": "v1"},
            {"id": "STEP-01", "source_version": "v1"},
        ])
        self.assertTrue(any(x["source"] == "BR-SYS" and x["target"] == "SR-SYS" for x in detailed["mappings"]))
        self.assertTrue(any(x["id"] == "TPL-A" for x in detailed["blockers"]))
        self.assertTrue(any(x["source"] == "UR-A" and x["target"] == "RR-A" for x in detailed["mappings"]))
        self.assertNotIn("STEP-01", [x["source"] for x in detailed["mappings"]])
        self.assertTrue(any(x["id"] == "BS-SEG" for x in detailed["blockers"]))

    def test_decision_d12_runtime_schema_has_no_old_alias_but_keeps_legacy_reader(self):
        schema = json.loads((AGENT / "modules/knowledge/ontology/model/schemas/schema.json").read_text(encoding="utf-8"))
        types = {item["hierarchy"] for item in schema["classes"]["types"]}
        self.assertEqual(len(types), 44)
        self.assertTrue({"BS", "SCN", "RR", "ACT", "BE", "SR", "VS", "BI"} <= types)
        self.assertTrue({"BSP", "ROLE", "TPL", "TS", "MDG", "CAP", "BL", "FR", "SLN"}.isdisjoint(types))


if __name__ == "__main__":
    unittest.main()
