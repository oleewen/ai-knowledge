"""AC01 — 在真实逻辑库上校验，保留 .docsconfig 的层级信息。"""
import json
import sys
import tempfile
import unittest

from dataclasses import replace
from pathlib import Path

HERE = str(Path(__file__).resolve().parent)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_four_layer_federation import (  # noqa: E402
    FourLayerFixture, LAYERS, SAMPLES, UNIFIED_CLI, ONTOLOGY_CLI, ENGINE_MODULE, _bash5,
)


class ModelVersionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.fx = FourLayerFixture(tmp.name)
        self.fx.place([row for row in SAMPLES if row[0] in ("BSD", "EC")],
                      rels={"BSD-ORDER-L1": "- parent: BD-ORDER\n- children: BSD-ORDER-L2\n- mapped_by: EC-SETTLE\n",
                            "EC-SETTLE": "- maps_to: BSD-ORDER-L1\n"})
        self.fx.place([("BSD", "BSD-ORDER-L2", "business", "enterprise", "BD-ORDER")],
                      rels={"BSD-ORDER-L2": "- parent: BSD-ORDER-L1\n"})
        for parent, child in zip(LAYERS, LAYERS[1:]):
            (self.fx.roots[child] / "docs/knowledge-links.yaml").write_text(
                f"links:\n  - type: parent\n    name: {parent}\n"
                f"    repository: https://github.com/test/{parent}.git\n"
                f"    path: ${{WORK_SPACE}}/{parent}\n    dir: docs\n")

    def reports(self, layer):
        root = self.fx.roots[layer]
        args = ["--json", "--docs-dir", str(root / "docs")]
        for name, cmd in (
            ("unified", [_bash5(), str(UNIFIED_CLI), "--json", "--repo", str(root)]),
            ("ontology", [sys.executable, str(ONTOLOGY_CLI), *args]),
            ("engine", [sys.executable, "-m", ENGINE_MODULE, "validate", *args]),
        ):
            result = self.fx.run(cmd)
            yield name, result.returncode, json.loads(result.stdout)

    def test_catalog(self):
        for layer, count in zip(LAYERS, (9, 9, 17, 9)):
            paths = {str(self.fx.paths[e]) for _, e, _, owner, _ in SAMPLES if owner == layer}
            self.assertEqual(count, len(paths))
            for name, result in self.fx.three_paths(layer).items():
                with self.subTest(layer=layer, cli=name):
                    report = json.loads(result.stdout)
                    if name == "unified":
                        found = {c["object"] for c in report["checks"]
                                 if c["rule"] == "structure.profile" and c["status"] == "PASS"}
                        self.assertFalse(paths - found)
                        self.assertFalse([c for c in report["checks"] if c["status"] == "FAIL"])
                    else:
                        found = {m.split("/knowledge/")[-1] for m in report["messages"]
                                 if m.startswith("markdown.profile: ")}
                        self.assertTrue({p.split("/knowledge/")[-1] for p in paths} <= found)
                        errors = [m for m in report["messages"] if not m.startswith("markdown.profile: ")]
                        self.assertIn(result.returncode, (0, 2), errors)

    def rejected(self, layer, path, reasons):
        for name, code, report in self.reports(layer):
            with self.subTest(cli=name, path=path.name):
                self.assertEqual(1, code)
                errors = ([str(c) for c in report["checks"] if c["status"] == "FAIL"]
                          if name == "unified" else report["messages"])
                self.assertTrue(any(str(path) in msg and any(r in msg for r in reasons)
                                    for msg in errors), errors[:4])

    def test_duplicate(self):
        source = self.fx.paths["VC-ORDER"]
        copy = source.with_name("VC-COPY.md")
        copy.write_bytes(source.read_bytes())
        self.rejected("enterprise", copy, ("多个 SSOT", "duplicate_full_id"))

    def test_layer(self):
        source = self.fx.paths["BR-NOTIFY"]
        target = self.fx.paths["VC-ORDER"].with_name(source.name)
        target.write_bytes(source.read_bytes())
        self.rejected("enterprise", target, ("首次定义层应为 business",))

    def test_alias(self):
        path = self.fx.paths["VC-ORDER"]
        path.write_text(path.read_text().replace("VC-ORDER", "ROLE-OLD")
                        .replace('"VC"', '"ROLE"').replace('"Value Chain"', '"Role"'))
        self.rejected("enterprise", path, ("旧别名 ROLE",))

    def test_legacy_read_only(self):
        path = self.fx.paths["BS-LOGISTICS"]
        for meaning in ("Business Segment", "Business Scenario", "Business Service"):
            original = path.read_text()
            text = original.replace("Business Solution", meaning).replace(
                "model_version: v2", "model_version: v1")
            path.write_text(text)
            for name, code, report in self.reports("enterprise"):
                with self.subTest(cli=name, meaning=meaning):
                    self.assertEqual(2, code)
                    self.assertIn(f"v1 只读 BS-LOGISTICS {meaning}", str(report))
                    self.assertEqual(text, path.read_text())
            path.write_text(original)

    def test_ambiguous(self):
        path = self.fx.paths["BS-LOGISTICS"]
        original = path.read_text()
        for marker in ("", "  model_version: unknown\n"):
            path.write_text(original.replace("  model_version: v2\n", marker))
            self.rejected("enterprise", path, ("版本歧义 BS-LOGISTICS",))

    def test_write(self):
        from modules.knowledge.ontology.model.profile import (
            parse_ontology_profile, render_ontology_profile,
        )
        source = self.fx.paths["BS-LOGISTICS"].read_text()
        old = source.replace("Business Solution", "Business Segment").replace(
            "model_version: v2", "model_version: v1")
        with self.assertRaisesRegex(ValueError, "只读"):
            render_ontology_profile(parse_ontology_profile(old, allow_legacy=True))
        written = render_ontology_profile(parse_ontology_profile(source))
        self.assertEqual(1, written.count("model_version:"))
        self.assertEqual(1, written.count("  id:"))
        self.assertEqual("v2", parse_ontology_profile(written).model_version)
        self.assertNotIn("Business Segment", written)
        path = self.fx.paths["BS-LOGISTICS"]
        path.write_text(source.replace("  version:", "  dual_write: true\n  version:"))
        self.rejected("enterprise", path, ("禁止双写",))

    def test_bsd_write_path(self):
        with self.assertRaises(ValueError):
            self.fx.relpath("BSD", "BSD-ORDER-L2", "business", "business", "BSD-ORDER-L1")

    def test_fr_is_read_only_in_v1_only(self):
        from modules.knowledge.ontology.model.profile import (
            parse_ontology_profile, render_ontology_profile,
        )
        from test_four_layer_federation import _ENTITY
        current = _ENTITY.format(eid="FR-OLD", typ="Functional Requirement", pers="product",
                                 base="FR", hier="FR", extra="", rels="")
        old = current.replace("model_version: v2", "model_version: v1")
        with self.assertRaisesRegex(ValueError, "迁移读取"):
            parse_ontology_profile(old)
        profile = parse_ontology_profile(old, allow_legacy=True)
        with self.assertRaisesRegex(ValueError, "只读"):
            render_ontology_profile(profile)
        with self.assertRaisesRegex(ValueError, "FR"):
            parse_ontology_profile(current, allow_legacy=True)
        feature = self.fx.paths["FT-ETA"].read_text()
        with self.assertRaisesRegex(ValueError, "FR"):
            render_ontology_profile(replace(parse_ontology_profile(feature), id="FR-OLD"))
        disguised = feature.replace("FT-ETA", "FR-OLD")
        with self.assertRaisesRegex(ValueError, "FR"):
            parse_ontology_profile(disguised, allow_legacy=True)

    def test_v1_inventory(self):
        # 9287f7e1 的历史清单，独立于运行时 schema。
        historical = (
            ('VC', 'Value Chain', 'business', 'enterprise'),
            ('BD', 'Business Domain', 'business', 'enterprise'),
            ('BSD-L1', 'Business Subdomain', 'business', 'enterprise'),
            ('EC', 'Enterprise Capability', 'business', 'enterprise'),
            ('BU', 'Business Unit', 'business', 'enterprise'),
            ('BS', 'Business Segment', 'business', 'enterprise'),
            ('TC', 'Technical Capability', 'technical', 'enterprise'),
            ('TPL', 'Technical Platform', 'technical', 'enterprise'),
            ('DC', 'Domain Capability', 'business', 'business'),
            ('SCN', 'Business Scenario', 'business', 'business'),
            ('BP', 'Business Process', 'business', 'business'),
            ('BSP', 'Business Subprogram', 'business', 'business'),
            ('ROLE', 'Role', 'business', 'business'),
            ('BO', 'Business Object', 'business', 'business'),
            ('PD', 'Product', 'product', 'business'),
            ('DD', 'Data Domain', 'data', 'business'),
            ('BC', 'Bounded Context', 'business', 'system'),
            ('DE', 'Domain Entity', 'business', 'system'),
            ('VO', 'Value Object', 'business', 'system'),
            ('DMS', 'Domain Service', 'business', 'system'),
            ('EVT', 'Domain Event', 'business', 'system'),
            ('AGG', 'Aggregate', 'business', 'system'),
            ('AB', 'Aggregate Behavior', 'business', 'system'),
            ('PM', 'Product Module', 'product', 'system'),
            ('FT', 'Feature', 'product', 'system'),
            ('FR', 'Functional Requirement', 'product', 'system'),
            ('UC', 'Use Case', 'product', 'system'),
            ('BR', 'Business Rule', 'product', 'system'),
            ('SYS', 'System', 'application', 'system'),
            ('SC', 'System Capability', 'application', 'system'),
            ('APP', 'Application', 'application', 'system'),
            ('MS', 'Microservice', 'application', 'system'),
            ('DS', 'Data Store', 'data', 'system'),
            ('ENT', 'Entity', 'data', 'system'),
            ('AC', 'Application Capability', 'application', 'application'),
            ('API', 'API Endpoint', 'application', 'application'),
            ('TBL', 'Data Table', 'data', 'application'),
            ('PDS', 'Physical Data Structure', 'data', 'application'),
            ('MW', 'Middleware', 'technical', 'application'),
            ('CMP', 'Component', 'technical', 'application'),
        )
        from test_four_layer_federation import _ENTITY
        identities = {"MS": "APP-OLD/MS-OLD", "API": "APP-OLD/MS-OLD/API-OLD",
                      "BSD-L1": "BSD-OLD-L1"}
        originals = {}
        for hierarchy, meaning, view, owner in historical:
            eid = identities.get(hierarchy, hierarchy + "-OLD")
            path = self.fx.roots[owner] / "docs/knowledge" / view / (eid.split("/")[-1] + ".md")
            path.parent.mkdir(exist_ok=True, parents=True)
            text = _ENTITY.format(eid=eid, typ=meaning, pers=view, base=hierarchy,
                                  hier=hierarchy, extra="", rels="")
            path.write_text(text.replace("model_version: v2", "model_version: v1"))
            originals[path] = path.read_bytes()
        for layer in LAYERS:
            for name, result in self.fx.three_paths(layer).items():
                with self.subTest(layer=layer, cli=name):
                    report = json.loads(result.stdout)
                    self.assertEqual(2, result.returncode)
                    for hierarchy, meaning, view, owner in historical:
                        if name != "unified" or owner == layer:
                            eid = identities.get(hierarchy, hierarchy + "-OLD")
                            self.assertIn(f"v1 只读 {eid} {meaning} ({view}/{owner})", str(report))
        for path, content in originals.items():
            self.assertEqual(content, path.read_bytes())

    def test_alias_in_identity(self):
        path = self.fx.paths["VC-ORDER"]
        target = path.with_name("ROLE-ORDER.md")
        path.rename(target)
        target.write_text(target.read_text().replace("VC-ORDER", "ROLE-ORDER"))
        self.rejected("enterprise", target, ("旧别名 ROLE",))

    def test_compatibility_writer(self):
        from modules.knowledge.instance.cli.scripts.knowledge_validation import ontology_profile
        path = self.fx.paths["BS-LOGISTICS"]
        profile = ontology_profile.parse_ontology_profile(path.read_text())
        self.assertIn("model_version:", ontology_profile.render_ontology_profile(profile))

    def test_build_keeps_target_when_legacy_is_present(self):
        docs = self.fx.roots["enterprise"] / "docs"
        cmd = [sys.executable, "-m", ENGINE_MODULE, "validate", "--json",
               "--docs-dir", str(docs), "--build-db"]
        result = self.fx.run(cmd)
        self.assertEqual(0, result.returncode, result.stdout[-500:])
        db = docs / ".knowledge-index/knowledge.sqlite3"
        baseline = db.read_bytes()
        path = self.fx.paths["BS-LOGISTICS"]
        path.write_text(path.read_text().replace("Business Solution", "Business Segment")
                        .replace("model_version: v2", "model_version: v1"))
        result = self.fx.run(cmd)
        self.assertEqual(2, result.returncode)
        self.assertIn("v1 只读 BS-LOGISTICS", result.stdout)
        self.assertEqual(baseline, db.read_bytes())
