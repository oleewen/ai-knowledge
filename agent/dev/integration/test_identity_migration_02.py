"""AC17 只通过联邦命令读取四层 Markdown。"""
import hashlib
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

    def test_product_requires_evidence(self):
        self.legacy("business", "PD-OLD", "Product")
        self.legacy("business", "PD-MANY", "Product",
                    "## 关系\n- implemented_by: SYS-A\n- implemented_by: SYS-B")
        report = self.preview()
        self.assertEqual({"PD-OLD", "PD-MANY"}, {b["id"] for b in report["blockers"]})
        self.assertFalse(report["mappings"])

    def test_renamed_source_blocks_until_rollback(self):
        path = self.legacy("business", "PD-SALE", "Product")
        original = path.read_bytes()
        review = self.fx.base / "review.json"
        review.write_text(json.dumps({"PD-SALE": dict(
            sha256=hashlib.sha256(original).hexdigest(), evidence="review-43",
            line="PL-SALE", products={"SYS-A": "PD-WEB"})}))
        command = [sys.executable, "-m", "modules.knowledge.federation.identity_migration",
                   "--review", str(review), *map(str, self.fx.roots.values())]
        before = self.fx.run(command)
        self.assertEqual(0, before.returncode, before.stderr)
        renamed = original.replace(b"PD-SALE", b"PL-SALE")
        path.write_bytes(renamed)
        modified = path.stat().st_mtime_ns
        result = self.fx.run(command)
        self.assertEqual(1, result.returncode, result.stderr)
        blockers = json.loads(result.stdout)["blockers"]
        self.assertTrue(any(b["id"] == "PD-SALE" and "未消费" in b["reason"] for b in blockers))
        self.assertEqual(modified, path.stat().st_mtime_ns)
        self.assertEqual(renamed, path.read_bytes())
        path.write_bytes(original)
        restored = self.fx.run(command)
        self.assertEqual(0, restored.returncode, restored.stderr)
        self.assertEqual(before.stdout, restored.stdout)
        self.assertEqual(original, path.read_bytes())

    def test_reviewed_inventory(self):
        decisions = {}

        def add(layer, key, meaning, **fields):
            path = self.legacy(layer, key, meaning)
            decisions[key] = dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                                  evidence="review-43", **fields)

        add("business", "PD-SALE", "Product", line="PL-SALE",
            products={"SYS-A": "PD-WEB", "SYS-B": "PD-POS"})
        add("business", "PD-MQ", "Technical Service", line="PL-MQ", services=["publish"])
        add("system", "FR-CANCEL", "Functional Requirement", requirement="FT-ETA#cancel")
        host = "APP-FF/MS-PARCEL"
        add("application", "AC-OLD", "Application Capability", host=host,
            capability="AC-CANCEL", operation="AS-STOP")
        add("application", "API-OLD", "API", host=host, primary="AS-STOP")
        add("application", "SYS-OLD", "Application Service", host=host, operation="AS-READ")
        for kind in ("DE", "VO", "DMS"):
            add("system", kind+"-OLD", kind, aggregate="AGG-PARCEL")
        self.legacy("enterprise", "EC-OLD", "Enterprise Capability",
                    "## 关系\n- maps_to: PD-SALE")
        history_path = self.legacy("system", "ASSESSMENT-1", "Assessment",
                    "version43: PD-SALE@abc evidence: sha256:123")
        history_path.write_text(history_path.read_text().replace(
            "  version:", "  locator: PD-SALE@abc\n  evidence_digest: sha256:123\n  version:"))
        self.legacy("system", "FR-01", "Stage")
        review = self.fx.base / "review.json"
        review.write_text(json.dumps(decisions))
        command = [sys.executable, "-m", "modules.knowledge.federation.identity_migration",
                   "--review", str(review), "--uncovered", "west", *map(str, self.fx.roots.values())]

        def snapshot():
            return {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in self.fx.base.rglob("*") if p.is_file()}

        before = snapshot()
        first = self.fx.run(command)
        self.assertEqual(0, first.returncode, first.stderr or first.stdout[:500])
        self.assertEqual(first.stdout, self.fx.run(command).stdout)
        self.assertEqual(before, snapshot())
        report = json.loads(first.stdout)
        rows = {r["target"]: r for r in report["mappings"]}
        self.assertEqual({"PL-SALE", "PD-WEB", "PD-POS", "PL-MQ", "PL-MQ#publish",
                          "FT-ETA#cancel", "AC-CANCEL", host+"/AS-STOP", host+"/AS-READ",
                          host+"/API-OLD", "DE-OLD", "VO-OLD", "DMS-OLD"}, set(rows))
        self.assertEqual("SYS-B", rows["PD-POS"]["system"])
        self.assertEqual(["EC-OLD"], rows["PD-WEB"]["references"])
        self.assertEqual(host+"/AS-STOP", rows[host+"/API-OLD"]["primary"])
        self.assertEqual("knowledge/application/"+host+"/AS-STOP.md", rows[host+"/AS-STOP"]["target_path"])
        for key in ("DE-OLD", "VO-OLD", "DMS-OLD"):
            self.assertEqual("application", rows[key]["target_layer"])
            self.assertEqual("AGG-PARCEL", rows[key]["aggregate"])
        self.assertEqual(["west"], report["uncovered"])
        self.assertTrue({"FR-01", "EC-OLD", "RR-BUYER"} <= set(report["unchanged"]))
        history = report["history"][0]
        self.assertIn("PD-SALE@abc evidence: sha256:123", history["snapshot"])
        self.assertEqual("PD-SALE@abc", history["locator"])
        self.assertEqual("sha256:123", history["evidence_digest"])
        self.assertEqual(before[history["path"]], history["sha256"])
        for row in rows.values():
            self.assertEqual(before[row["path"]], row["sha256"])

    def test_old_qualified_entry_and_platform(self):
        host = "APP-FF/MS-PARCEL"
        key = host+"/API-LEGACY"
        api = self.legacy("application", "API-LEGACY", "API Endpoint")
        api.write_text(api.read_text().replace("  model_version: v1\n", "").replace(
            'id: "API-LEGACY"', f'id: "{key}"'))
        platform = self.legacy("business", "PD-BUS", "Product")
        platform.write_text(platform.read_text().replace("  version:", """  main_definition_bs: BS-LOGISTICS
  supply_mode: mixed
  service_catalog: [publish]
  version:"""))
        review = self.fx.base / "review.json"
        decisions = {
            key: dict(source_version="0331b35a", host=host, primary="AS-ETA", evidence="entry",
                      sha256=hashlib.sha256(api.read_bytes()).hexdigest()),
            "PD-BUS": dict(line="PL-BUS", evidence="catalog",
                           sha256=hashlib.sha256(platform.read_bytes()).hexdigest())}
        cmd = [sys.executable, "-m", "modules.knowledge.federation.identity_migration",
               "--review", str(review), *map(str, self.fx.roots.values())]
        review.write_text(json.dumps(decisions))
        result = self.fx.run(cmd)
        report = json.loads(result.stdout)
        self.assertEqual(0, result.returncode, report["blockers"])
        rows = {r["target"]: r for r in report["mappings"]}
        self.assertEqual("0331b35a", rows[key]["source_version"])
        self.assertEqual(host+"/AS-ETA", rows[key]["primary"])
        self.assertEqual("BS-LOGISTICS", rows["PL-BUS"]["parent"])
        self.assertIn("PL-BUS#publish", rows)
        decisions[key]["host"] = "APP-OTHER/MS-PARCEL"
        review.write_text(json.dumps(decisions))
        blocked = self.fx.run(cmd)
        self.assertEqual(1, blocked.returncode)
        self.assertEqual([key], [r["id"] for r in json.loads(blocked.stdout)["blockers"]])

    def test_partial_scope_and_unresolved_hosts(self):
        review = self.fx.base / "review.json"
        decisions = {}
        for key in ("PD-A", "PD-B"):
            path = self.legacy("business", key, "Product")
            decisions[key] = dict(line="PL-"+key, products={"SYS-X": key},
                                  sha256=hashlib.sha256(path.read_bytes()).hexdigest(), evidence="split")
        api = self.legacy("application", "API-X", "API Endpoint")
        decisions["API-X"] = dict(host="APP-FF/MS-PARCEL", primary="AS-MISSING",
                                  sha256=hashlib.sha256(api.read_bytes()).hexdigest(), evidence="entry")
        self.legacy("business", "ACT-OLD", "Activity", "## 关系\n- maps_to: PD-A")
        self.legacy("business", "BP-OLD", "Business Process", "## 关系\n- maps_to: ACT-OLD")
        review.write_text(json.dumps(decisions))
        result = self.fx.run([sys.executable, "-m", "modules.knowledge.federation.identity_migration",
                              "--review", str(review), str(self.fx.roots["business"]),
                              str(self.fx.roots["application"])])
        self.assertEqual(1, result.returncode, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(set(decisions), {r["id"] for r in report["blockers"]})
        self.assertEqual(["enterprise", "system"], report["uncovered"])
        self.assertEqual(["ACT-OLD", "BP-OLD"], report["impact"]["PD-A"])
        self.assertEqual(decisions["PD-A"]["sha256"], report["rollback"][str(
            self.fx.roots["business"] / "docs/knowledge/PD-A.md")])

    def test_duplicate_reviews_are_not_last_writer_wins(self):
        review = self.fx.base / "review.json"
        review.write_text('{"PD-A":{"products":{"SYS-X":"PD-A","SYS-X":"PD-B"}}}')
        result = self.fx.run([sys.executable, "-m", "modules.knowledge.federation.identity_migration",
                              "--review", str(review), str(self.fx.roots["business"])])
        self.assertEqual(2, result.returncode)
        self.assertIn("SYS-X", result.stderr)
