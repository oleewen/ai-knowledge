"""AC17 只通过联邦命令读取四层 Markdown。"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_four_layer_federation import FourLayerFixture  # noqa: E402


class MigrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.fx = FourLayerFixture(temp.name)

    def legacy(self, layer, identity, meaning, body=""):
        path = self.fx.roots[layer] / "docs/knowledge" / (identity + ".md")
        path.write_text(f"""---
ontology:
  version: 1
  model_version: v1
  id: "{identity}"
  type: "{meaning}"
  hierarchy: "{identity.split('-')[0]}"
---
# {identity}

{body}
""")
        return path

    def preview(self, code=1):
        result = self.fx.run([sys.executable, "-m", "modules.knowledge.federation.identity_migration",
                              *map(str, self.fx.roots.values())])
        self.assertEqual(code, result.returncode, result.stderr)
        self.assertTrue(result.stdout, result.stderr)
        return json.loads(result.stdout)

    def test_metadata_reference(self):
        self.legacy("business", "ROLE-A", "Role")
        path = self.legacy("business", "ACT-PRINT", "Activity")
        path.write_text(path.read_text().replace('  version:', '  responsible_role: ROLE-A\n  version:'))
        flow = self.legacy("business", "BP-DESK", "Business Process")
        fields = """  role_refs: [ROLE-A]
  steps: '[{"role":"ROLE-A"}]'
"""
        flow.write_text(flow.read_text().replace("  version:", fields + "  version:"))
        note = self.legacy("business", "ACT-NOTE", "Activity")
        note.write_text(note.read_text().replace("  version:", "  description: ROLE-A\n  version:"))
        report = self.preview(0)
        self.assertEqual(["ACT-PRINT", "BP-DESK"], report["mappings"][0]["references"])
        refs = report["affected_references"][0]["references"]
        self.assertEqual({"responsible_role", "steps", "role_refs"}, {r["relation"] for r in refs})
        ref = next(r for r in refs if r["consumer"] == "ACT-PRINT")
        self.assertEqual(("ACT-PRINT", str(path), "responsible_role"),
                         (ref["consumer"], ref["path"], ref["relation"]))

    def test_stage_conflict(self):
        self.legacy("business", "BR-01", "Stage", "定义：业务政策")
        self.legacy("business", "BR-02", "Step", "定义：系统规则")
        self.legacy("business", "BS-03", "Task", "定义：业务场景")
        report = self.preview()
        conflicts = {"BR-01", "BR-02", "BS-03"}
        self.assertEqual(conflicts, {row["id"] for row in report["blockers"]})
        self.assertTrue(conflicts.isdisjoint(report["unchanged"]))
        self.assertEqual([], report["mappings"])

    def test_meanings(self):
        self.legacy("business", "BS-SVC", "Business Service")
        self.legacy("business", "BS-RET", "Business Scenario")
        self.legacy("enterprise", "BS-OLD", "Business Segment")
        self.legacy("system", "BR-CHECK", "Business Rule")
        self.legacy("business", "BR-LIMIT", "Business Rule", "业务政策：退款审核")
        self.legacy("system", "STAGE-01", "Stage")
        report = self.preview()
        rows = {r["source"]: r for r in report["mappings"]}
        self.assertEqual("SCN-RET", rows["BS-RET"]["target"])
        self.assertEqual("BS-OLD", rows["BS-OLD"]["target"])
        self.assertIn("业务服务", rows["BS-SVC"]["reason"])
        self.assertEqual("SR-CHECK", rows["BR-CHECK"]["target"])
        self.assertEqual("BR-LIMIT", rows["BR-LIMIT"]["target"])
        self.assertIn("STAGE-01", report["unchanged"])
        self.assertIn("BS-SVC", {b["id"] for b in report["blockers"]})

    def test_owners_and_reverse_references(self):
        cases = [
            ("business", "ROLE-A", "Role", "RR-A", "business"),
            ("business", "UR-B", "User Role", "RR-B", "business"),
            ("business", "BSP-C", "Business Subprogram", "BP-C", "business"),
            ("business", "BSP-D", "Business Subprogram", "BP-ORDER#BSP-D", "business"),
            ("enterprise", "TPL-E", "Technical Platform", "PD-ORDER#TPL-E", "business"),
            ("enterprise", "TS-F", "Technical Service", "PD-ORDER#TS-F", "business"),
            ("business", "MDG-G", "Master Data Group", "DD-G", "system"),
            ("business", "BSD-H-L2", "Business Subdomain", "BSD-H-L2", "enterprise"),
            ("business", "DD-I", "Data Domain", "DD-I", "system"),
        ]
        bodies = {"BSP-C": "定义：独立流程", "BSP-D": "定义：局部控制\n## 关系\n- parent: BP-ORDER",
                  "TPL-E": "## 关系\n- parent: PD-ORDER", "TS-F": "## 关系\n- parent: PD-ORDER"}
        consumer = self.fx.paths["TBL-PARCEL"]
        refs = []
        for layer, key, meaning, _, _ in cases:
            self.legacy(layer, key, meaning, bodies.get(key, ""))
            refs.append(f"- references: [{key}](../{key}.md)")
        consumer.write_text(consumer.read_text().replace("## 跨视角", "## 跨视角\n" + "\n".join(refs)))
        report = self.preview()
        rows = {r["source"]: r for r in report["mappings"]}
        for layer, key, _, target, owner in cases:
            with self.subTest(key=key):
                row = rows[key]
                self.assertEqual((layer, target, owner, "v1"),
                                 (row["layer"], row["target"], row["target_layer"], row["version"]))
                self.assertTrue(row["reason"])
                self.assertEqual(["TBL-PARCEL"], row["references"])
                self.assertIn(str(consumer), str(report["affected_references"]))

    def test_conflicts_repeatability_and_read_only(self):
        def snapshot():
            return {p: (p.stat().st_mtime_ns, p.read_bytes())
                    for p in self.fx.base.rglob("*") if p.is_file()}

        self.assertEqual([], self.preview(0)["blockers"])
        missing = self.legacy("business", "BS-MISSING", "Business Scenario")
        missing.write_text(missing.read_text().replace("  model_version: v1\n", ""))
        self.legacy("business", "BS-UNKNOWN", "Unknown")
        self.legacy("business", "BS-CROSS", "Business Scenario", "定义：业务板块")
        self.legacy("business", "ROLE-BUYER", "Role")
        self.legacy("business", "BS-OK", "Business Scenario")
        self.legacy("business", "BSP-UNKNOWN", "Business Subprogram",
                    "## 关系\n- parent: BP-ORDER")
        before = snapshot()
        first = self.preview()
        self.assertEqual(first, self.preview())
        self.assertEqual(before, snapshot())
        self.assertEqual({"BS-MISSING", "BS-UNKNOWN", "BS-CROSS", "ROLE-BUYER", "BSP-UNKNOWN"},
                         {b["id"] for b in first["blockers"]})
        self.assertEqual({"BS-OK": "SCN-OK", "ROLE-BUYER": "RR-BUYER"},
                         {r["source"]: r["target"] for r in first["mappings"]})
        self.assertTrue({"RR-BUYER", "APP-FF/MS-PARCEL/API-ETA", "BR-NOTIFY",
                         "BS-LOGISTICS", "DD-ORDER"} <= set(first["unchanged"]))

    def test_definition_and_version_override_prefix_guesses(self):
        self.legacy("system", "BR-POLICY", "Business Rule", "定义：业务政策")
        self.legacy("business", "BS-BODY", "BS", "定义：业务场景")
        self.legacy("business", "BR-01", "Stage", "定义：阶段编号")
        self.legacy("business", "ROLE-AMB", "Unknown")
        self.legacy("business", "ROLE-DUP", "Role")
        self.legacy("business", "UR-DUP", "User Role")
        self.legacy("business", "DD-DUP", "Data Domain")
        self.legacy("system", "DD-DUP", "Data Domain")
        path = self.legacy("enterprise", "BS-WRONG", "Business Scenario")
        path.write_text(path.read_text().replace("model_version: v1", "model_version: v2"))
        report = self.preview()
        rows = {r["source"]: r for r in report["mappings"]}
        self.assertEqual("BR-POLICY", rows["BR-POLICY"]["target"])
        self.assertEqual("business", rows["BR-POLICY"]["target_layer"])
        self.assertEqual("SCN-BODY", rows["BS-BODY"]["target"])
        self.assertIn("BR-01", report["unchanged"])
        self.assertNotIn("ROLE-AMB", rows)
        self.assertNotIn("BS-WRONG", rows)
        self.assertTrue({"ROLE-AMB", "ROLE-DUP", "UR-DUP", "DD-DUP", "BS-WRONG"}
                        <= {b["id"] for b in report["blockers"]})
        self.assertEqual(2, len({b["path"] for b in report["blockers"] if b["id"] == "DD-DUP"}))

    def test_incomplete_evidence_cannot_clear_cutover(self):
        self.legacy("system", "BR-UNKNOWN", "Unknown")
        self.legacy("business", "BS-INVALID", "Business Scenario").write_text(
            "---\nontology:\n  id: BS-INVALID\n  id: BS-SECOND\n---\n")
        self.legacy("business", "BSP-NOHOST", "Business Subprogram", "定义：局部控制")
        self.legacy("business", "BS-KNOWN", "Business Scenario")
        report = self.preview()
        self.assertIn("BS-INVALID.md", str(report["blockers"]))
        self.assertTrue({"BR-UNKNOWN", "BSP-NOHOST"} <= {b["id"] for b in report["blockers"]})
        self.assertNotIn("SR-UNKNOWN", str(report["mappings"]))
        self.assertIn("SCN-KNOWN", str(report["mappings"]))
