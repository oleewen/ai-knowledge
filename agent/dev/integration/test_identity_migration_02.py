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

    def test_enterprise_layout(self):
        from modules.knowledge.instance.document import markdown
        from modules.knowledge.instance.document.identity_paths import resolve_entity_identity
        from modules.knowledge.ontology.model.profile import parse_ontology_profile

        for key, old, new in [
            ("VC-ORDER", "VC-ORDER/VC-ORDER", "VC/VC-ORDER"),
            ("VS-ORDER", "VS/VS-ORDER/VS-ORDER", "VS/VS-ORDER"),
            ("BI-ORDER", "BI/BI-ORDER/BI-ORDER", "BI/BI-ORDER"),
            ("EC-SETTLE", "BD-ORDER/EC/EC-SETTLE", "EC/EC-SETTLE"),
            ("EC-SETTLE", "VC-ORDER/EC/EC-SETTLE", "EC/EC-SETTLE"),
        ]:
            meta, _ = markdown.parse_frontmatter(self.fx.paths[key].read_text())
            profile = parse_ontology_profile(meta)
            self.assertEqual(f"knowledge/business/{new}.md",
                             markdown.entity_relpath("business", key, bundle="enterprise"))
            for path in (old, new):
                result = resolve_entity_identity(profile, "enterprise", f"knowledge/business/{path}.md")
                self.assertEqual("PASS", result.status, result.evidence)
        self.assertEqual("UNVERIFIED", resolve_entity_identity(
            profile, "enterprise", "knowledge/business/BS-X/EC/EC-SETTLE.md").status)
        self.assertEqual("knowledge/business/BD/BD-A/BSD-X-L3.md",
                         markdown.entity_relpath("business", "BSD-X-L3", "BD-A", "enterprise"))

    def test_legacy_link(self):
        from modules.knowledge.federation.links import cross_layer_href, validate_http_href

        docs = self.fx.roots["business"] / "docs"
        (docs / "knowledge-links.yaml").write_text(
            "links:\n  - type: parent\n    name: enterprise\n"
            "    repository: https://github.com/test/enterprise.git\n"
            "    path: ${WORK_SPACE}/enterprise\n    dir: docs\n")
        current = self.fx.paths["VC-ORDER"]
        old = current.parent.parent / "VC-ORDER/VC-ORDER.md"
        old.parent.mkdir()
        current.rename(old)
        url = cross_layer_href(docs, "VC-ORDER")
        self.assertTrue(url.endswith("/VC-ORDER/VC-ORDER.md"), url)
        self.assertIsNone(validate_http_href(docs, url))
        current.write_bytes(old.read_bytes())
        with self.assertRaises(ValueError):
            cross_layer_href(docs, "VC-ORDER")

    def test_layout_preview(self):
        target = self.fx.paths["EC-SETTLE"]
        old = target.parent.parent / "BD-ORDER/EC/EC-SETTLE.md"
        old.parent.mkdir(parents=True)
        target.rename(old)
        docs = self.fx.roots["enterprise"] / "docs"
        overview = docs / "knowledge/overview/A-overview.md"
        overview.parent.mkdir()
        overview.write_text("| 主标题 | 副标题 | 归档业务知识 |\n| --- | --- | --- |\n"
                            "| 能力 | 分工 | [U] EC-SETTLE 核对 |\n")
        index = docs / "INDEX-GUIDE.md"
        index.write_text("[能力](knowledge/business/BD-ORDER/EC/EC-SETTLE.md)")
        report = self.preview(0)
        self.assertEqual(report, self.preview(0))
        row, = report["mappings"]
        self.assertEqual(("EC-SETTLE", "EC-SETTLE", "knowledge/business/EC/EC-SETTLE.md"),
                         (row["source"], row["target"], row["target_path"]))
        self.assertIn("DC-ETA", row["references"])
        self.assertIn(str(index), row["affected_paths"])
        self.assertEqual("[U] EC-SETTLE 核对", report["archive_rows"][0]["delta"])
        self.assertEqual(old.read_bytes(), report["snapshot"]["files"][str(old)]["content"].encode())
        self.assertFalse(target.exists())
        target.write_bytes(old.read_bytes())
        self.assertIn("重复主定义", str(self.preview()["blockers"]))

    def test_verify_snapshot(self):
        target = self.fx.paths["VC-ORDER"]
        old = target.parent.parent / "VC-ORDER/VC-ORDER.md"
        old.parent.mkdir()
        target.rename(old)
        report = self.preview(0)
        saved = self.fx.base / "before.json"
        saved.write_text(json.dumps(report))
        command = [sys.executable, "-m", "modules.knowledge.federation.identity_migration",
                   *map(str, self.fx.roots.values()), "--verify-snapshot", str(saved)]
        check = self.fx.run(command)
        self.assertEqual(0, check.returncode, check.stderr)
        target.write_text("他人写入")
        old.write_text(old.read_text() + "\n来源变化")
        check = self.fx.run(command)
        self.assertEqual(1, check.returncode, check.stderr)
        changes = json.loads(check.stdout)["changes"]
        self.assertEqual({str(target), str(old)}, {change["path"] for change in changes})
        self.assertEqual("他人写入", target.read_text())
        self.assertIn("目标路径已占用", str(self.preview()["blockers"]))
        self.assertEqual(check.stdout, self.fx.run(command).stdout)

    def test_historical_semantics(self):
        from test_four_layer_federation import ROOT
        # 固定 1906be52 的混合归属和无版本输入，避免当前模板迁移后丢失反例。
        for layer, key, meaning, description in [
            ("enterprise", "BS-EXAMPLE", "Business Solution", "演示同一方案维护业务产品和技术服务型产品。"),
            ("enterprise", "TC-EXAMPLE", "Technical Capability", "企业层首次定义的技术能力；可在企业层多级分解。"),
            ("business", "PL-PLATFORM-EXAMPLE", "Product Line", "业务层首次定义的技术服务型 PL；平台服务目录内嵌。"),
        ]:
            body = "## 关系\n\n- parent: BS-EXAMPLE" if layer == "business" else ""
            path = self.legacy(layer, key, meaning, body)
            version = "  model_version: v2\n" if key == "BS-EXAMPLE" else ""
            path.write_text(path.read_text().replace("  model_version: v1\n",
                                                      version + f'  description: "{description}"\n'))
        for key, layer in [("PL-EXAMPLE", "business"), ("BP-EXAMPLE", "business"),
                           ("MW-EXAMPLE", "application")]:
            source, = (ROOT / layer / "knowledge").rglob(key + ".md")
            dest = self.fx.roots[layer] / "docs" / source.relative_to(ROOT / layer)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(source.read_bytes())
        report = self.preview()
        sources = {item["id"]: item for item in report["sources"]}
        self.assertEqual({"BS-EXAMPLE", "PL-PLATFORM-EXAMPLE", "TC-EXAMPLE"},
                         {b["id"] for b in report["blockers"]})
        self.assertEqual({"BP-EXAMPLE", "PL-EXAMPLE", "PL-PLATFORM-EXAMPLE"},
                         {r["consumer"] for r in sources["BS-EXAMPLE"]["inbound"]})
        self.assertEqual("MW-EXAMPLE", sources["TC-EXAMPLE"]["inbound"][0]["consumer"])
        self.assertIn("主库连接", sources["MW-EXAMPLE"]["description"])
        self.assertIn("平台服务目录", sources["PL-PLATFORM-EXAMPLE"]["description"])
        self.assertIn("技术服务", sources["PL-PLATFORM-EXAMPLE"]["reason"])
        for item in sources.values():
            self.assertEqual(report["rollback"][item["path"]], item["sha256"])

    def test_domain_review(self):
        path = self.fx.paths["BS-LOGISTICS"]
        assignments = '[{"ec":"EC-SETTLE","domain":"BD-ORDER"},{"ec":"EC-SETTLE","domain":"BD-B"}]'
        path.write_text(path.read_text().replace("  version:", f"  ec_assignments: '{assignments}'\n  version:"))
        report = self.preview()
        self.assertIn("domain", str(report["blockers"]))
        review = self.fx.base / "review.json"
        entry = dict(sha256=report["rollback"][str(path)], evidence="原始分配记录",
                     decisions={"domain[0]": "责任域由能力派生"})
        command = [sys.executable, "-m", "modules.knowledge.federation.identity_migration",
                   *map(str, self.fx.roots.values()), "--review", str(review)]
        review.write_text(json.dumps({"BS-LOGISTICS": entry}))
        self.assertEqual(1, self.fx.run(command).returncode)
        entry["decisions"]["domain[1]"] = "使用场景，保留"
        review.write_text(json.dumps({"BS-LOGISTICS": entry}))
        result = self.fx.run(command)
        self.assertEqual(0, result.returncode, result.stderr)
        source = next(s for s in json.loads(result.stdout)["sources"] if s["id"] == "BS-LOGISTICS")
        self.assertEqual(entry, source["review"])
        path.write_text(path.read_text() + "\n变化")
        self.assertEqual(1, self.fx.run(command).returncode)

    def test_missing_model_requires_source_commit(self):
        path = self.legacy("enterprise", "TC-EXAMPLE", "Technical Capability")
        path.write_text(path.read_text().replace("  model_version: v1\n", ""))
        review = self.fx.base / "review.json"
        entry = dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                     evidence="核对原始主库连接", decisions={"technology": "保留技术准入与原绑定"})
        command = [sys.executable, "-m", "modules.knowledge.federation.identity_migration",
                   *map(str, self.fx.roots.values()), "--review", str(review)]
        for version in (None, "abc1234", "ABCDEF12", "a" * 41, 12345678, "1906be52", "a" * 40):
            if version is not None:
                entry["source_version"] = version
            review.write_text(json.dumps({"TC-EXAMPLE": entry}))
            result = self.fx.run(command)
            report = json.loads(result.stdout)
            if version in ("1906be52", "a" * 40):
                self.assertEqual(0, result.returncode, result.stderr)
                source = next(s for s in report["sources"] if s["id"] == "TC-EXAMPLE")
                self.assertEqual(version, source["source_version"])
            else:
                self.assertEqual(1, result.returncode, version)
                self.assertIn("source_version", str(report["blockers"]))
                self.assertNotIn("TC-EXAMPLE", report["unchanged"])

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
