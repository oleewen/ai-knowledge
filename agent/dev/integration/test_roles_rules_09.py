"""AC13 业务职责与政策的联邦验收。"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_identity_inheritance_05 as inheritance


class ReviewTests(unittest.TestCase):
    reports = inheritance.IdentityTests.reports
    rejected = inheritance.federation.ModelVersionTests.rejected

    def setUp(self):
        inheritance.IdentityTests.setUp(self)
        self.root = self.fx.roots["business"] / "docs"
        self.role = dict(authority="退款审核", operation_scope="复核、驳回", data_scope="本区域订单")
        self.place("RR-AUDIT", **self.role)

    def place(self, key, **fields):
        self.fx.place([(key.split("-")[0], key, "business", "business", None)],
                      extras={key: fields})

    def test_executor(self):
        from modules.knowledge.federation.roles_rules import query_role
        path = self.fx.paths["RR-AUDIT"]
        original = path.read_bytes()
        for actor in ("人员甲", "人员乙", "自动审核服务"):
            self.place("ACT-AUDIT", responsible_role="RR-AUDIT", execution_actor=actor)
            result = query_role(self.root, "RR-AUDIT")
            self.assertEqual(self.role, result["permissions"])
            self.assertEqual({"ACT-AUDIT": actor}, result["executors"])
            self.assertEqual(original, path.read_bytes())

    def test_permissions(self):
        for name, code, report in self.reports("business"):
            self.assertIn(code, (0, 2), (name, report))
        for field in self.role:
            self.place("RR-AUDIT", **{k: v for k, v in self.role.items() if k != field})
            self.rejected("business", self.fx.paths["RR-AUDIT"], (field,))

    def policy(self, *extra):
        self.place("BR-REFUND", policy="amount_review", rule_statements=json.dumps([
            dict(effective_from="2026-07-01", threshold=3000, approved=True, applicable_scope={"region": "CN"}),
            dict(effective_from="2026-01-01", effective_to="2026-06-30",
                 threshold=5000, approved=True, applicable_scope={"region": "CN"}), *extra]))

    def test_effective_date(self):
        from modules.knowledge.federation.roles_rules import query_review
        self.policy()
        for day, threshold, required in (("2026-06-30", 5000, False), ("2026-07-01", 3000, True)):
            result = query_review([self.root], "BR-REFUND", day, 4000, {"region": "CN"})
            self.assertEqual(threshold, result["threshold"])
            self.assertIs(required, result["review_required"])

    def test_reuse(self):
        from modules.knowledge.federation.roles_rules import query_review
        self.policy(dict(effective_from="2027-01-01", threshold=9000, approved=False,
                         applicable_scope={"region": "CN"}))
        self.place("ACT-AUDIT", responsible_role="RR-AUDIT", independent_rule="BR-REFUND")
        other = self.fx.base / "returns"
        other.mkdir()
        config = (self.root.parent / ".docsconfig").read_text()
        (other / ".docsconfig").write_text(config.replace("REPO_DIR=business", "REPO_DIR=returns"))
        self.fx.roots["business"] = other
        self.place("ACT-RETURN", responsible_role="RR-AUDIT", independent_rule="BR-REFUND",
                   restrictions="附退货单")
        (other / "docs/knowledge-links.yaml").write_bytes((self.root / "knowledge-links.yaml").read_bytes())
        for day in ("2026-08-01", "2027-01-01"):
            result = query_review([other / "docs", self.root], "BR-REFUND", day, 4000, {"region": "CN"})
            self.assertTrue(result["review_required"])
            self.assertEqual({"ACT-AUDIT": {"role": "RR-AUDIT", "restriction": None},
                              "ACT-RETURN": {"role": "RR-AUDIT", "restriction": "附退货单"}},
                             result["consumers"])
        self.assertFalse(list(other.rglob("BR-*.md")))

    def test_scope_and_conflict(self):
        from modules.knowledge.federation.roles_rules import query_review
        self.policy()
        for scope in ({}, {"region": "US"}):
            result = query_review([self.root], "BR-REFUND", "2026-08-01", 4000, scope)
            self.assertIsNone(result["review_required"])
        self.policy(dict(effective_from="2026-08-01", threshold=7000, approved=True, applicable_scope={"region": "CN"}))
        with self.assertRaisesRegex(ValueError, "BR-REFUND.*冲突"):
            query_review([self.root], "BR-REFUND", "2026-08-01", 4000, {"region": "CN"})

    def test_policy_validation(self):
        self.policy()
        for name, code, report in self.reports("business"):
            self.assertIn(code, (0, 2), (name, report))
        self.policy(dict(effective_from="2026-02-30", threshold=1, applicable_scope={}))
        self.rejected("business", self.fx.paths["BR-REFUND"], ("effective_from",))

    def test_reopen(self):
        from modules.knowledge.federation.roles_rules import query_role, query_review
        from modules.knowledge.ontology.model import frontmatter
        from modules.knowledge.ontology.model.profile import parse_ontology_profile, render_ontology_profile
        self.policy()
        self.place("ACT-AUDIT", responsible_role="RR-AUDIT", execution_actor="甲",
                   independent_rule="BR-REFUND", restrictions="附凭证")
        for key in ("RR-AUDIT", "ACT-AUDIT", "BR-REFUND"):
            path = self.fx.paths[key]
            text = path.read_text()
            match = frontmatter.FRONTMATTER_RE.match(text)
            profile = parse_ontology_profile(frontmatter.parse(match[1]))
            path.write_text(render_ontology_profile(profile) + text[match.end():])
        role = query_role(self.root, "RR-AUDIT")
        self.assertEqual({"ACT-AUDIT": "甲"}, role["executors"])
        result = query_review([self.root], "BR-REFUND", "2026-07-01", 3000, {"region": "CN"})
        self.assertTrue(result["review_required"])
        self.assertEqual("附凭证", result["consumers"]["ACT-AUDIT"]["restriction"])

    def test_other_policy(self):
        self.place("BR-NOTICE", policy="通知", rule_statements="仅在退款完成时通知")
        for name, code, report in self.reports("business"):
            self.assertIn(code, (0, 2), (name, report))

    def test_missing_approval(self):
        from modules.knowledge.federation.roles_rules import query_review
        self.place("BR-REFUND", policy="amount_review", rule_statements=json.dumps([
            dict(effective_from="2026-01-01", threshold=3000, applicable_scope={})]))
        result = query_review([self.root], "BR-REFUND", "2026-08-01", 4000, {})
        self.assertIsNone(result["review_required"])

    def test_published_fields(self):
        from test_four_layer_federation import SCHEMA
        fields = json.loads(SCHEMA.read_text())["profiles"]["entity"]["hierarchy_fields"]
        self.assertTrue(self.role.keys() <= set(fields["RR"]["required"]))
        self.assertTrue({"independent_rule", "execution_actor", "restrictions"} <= set(fields["ACT"]["optional"]))
        self.assertIn("policy", fields["BR"]["optional"])
