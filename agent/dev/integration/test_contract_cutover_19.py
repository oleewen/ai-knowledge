"""四层切换前必须区分旧定义和缺失目标。"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_model_version_01 as model


class CutoverTests(unittest.TestCase):
    setUp = model.ModelVersionTests.setUp

    def reports(self, layer):
        for name, run in self.fx.three_paths(layer).items():
            yield name, run.returncode, json.loads(run.stdout)

    def test_legacy_parent_blocks_cutover_and_restores(self):
        path = self.fx.paths["EC-SETTLE"]
        original = path.read_bytes()
        path.write_bytes(original.replace(b"model_version: v2", b"model_version: v1"))
        for cli, code, report in self.reports("business"):
            with self.subTest(cli=cli):
                errors = ([c["evidence"] for c in report["checks"] if c["status"] == "FAIL"]
                          if cli == "unified" else report["messages"])
                self.assertEqual(1, code, errors[:3])
                self.assertTrue(any("EC-SETTLE" in e and "v1" in e and "迁移" in e
                                    for e in errors), errors[-5:])
                self.assertNotIn("目标不存在: EC-SETTLE", str(errors))
        path.write_bytes(original)
        for cli, code, report in self.reports("business"):
            self.assertIn(code, (0, 2), cli + str(report)[-500:])

    def test_parallel_old_definition_blocks_even_with_valid_parent(self):
        path = self.fx.paths["EC-SETTLE"]
        old = path.with_name("EC-OLD.md")
        old.write_bytes(path.read_bytes().replace(b"model_version: v2", b"model_version: v1"))
        for cli, code, report in self.reports("business"):
            with self.subTest(cli=cli):
                self.assertEqual(1, code)
                self.assertIn("迁移前禁止引用", str(report))

    def test_public_paths_match_all_43_definitions(self):
        from modules.knowledge.instance.document.identity_paths import expected_relpath
        from modules.knowledge.ontology.model.profile import parse_ontology_profile

        for kind, identity, _, layer, parent in model.SAMPLES:
            with self.subTest(kind=kind):
                path = self.fx.paths[identity]
                profile = parse_ontology_profile(path.read_text())
                expected = path.relative_to(self.fx.roots[layer] / "docs")
                self.assertEqual(expected, expected_relpath(profile, layer, parent))

    def test_missing_parent_is_not_a_migration(self):
        path = self.fx.paths["DC-ETA"]
        path.write_text(path.read_text().replace("EC-SETTLE", "EC-ABSENT"))
        for cli, code, report in self.reports("business"):
            with self.subTest(cli=cli):
                self.assertEqual(1, code)
                self.assertIn("EC-ABSENT", str(report))
                self.assertIn("未找到目标" if cli == "unified" else "目标不存在", str(report))
                self.assertNotIn("迁移前禁止引用", str(report))

    def test_index_and_template_publish_only_their_layer(self):
        from modules.knowledge.indexing.navigation import render_entity_index_block, select_index_template

        for layer in model.LAYERS:
            with self.subTest(layer=layer):
                kinds = {kind for kind, _, _, owner, _ in model.SAMPLES if owner == layer}
                template = select_index_template(layer).read_text()
                note = next(line for line in template.splitlines() if line.startswith("| 首次定义 |"))
                self.assertEqual(kinds, set(note.split("|")[2].strip().split(" / ")))
                block = render_entity_index_block(self.fx.roots[layer] / "docs", layer)
                self.assertEqual(kinds, set(block.split("**")[1].split(" / ")))
                for _, identity, _, owner, _ in model.SAMPLES:
                    if owner == layer:
                        self.assertIn(identity, block)

    def test_legacy_never_enters_published_index(self):
        from modules.knowledge.indexing.navigation import render_entity_index_block

        path = self.fx.paths["BS-LOGISTICS"]
        original = path.read_text()
        root = self.fx.roots["enterprise"] / "docs"
        baseline = render_entity_index_block(root, "enterprise")
        path.write_text(original.replace("Business Solution", "Business Segment")
                        .replace("model_version: v2", "model_version: v1"))
        with self.assertRaisesRegex(ValueError, "v1 只读 BS-LOGISTICS"):
            render_entity_index_block(root, "enterprise")
        path.write_text(original)
        self.assertEqual(baseline, render_entity_index_block(root, "enterprise"))

    def test_business_policy_needs_no_system_execution_location(self):
        for cli, _, report in self.reports("business"):
            with self.subTest(cli=cli):
                self.assertNotIn("BR 执行位置", str(report))

    def test_role_rejects_empty_permission(self):
        self.fx.place([row for row in model.SAMPLES if row[0] == "RR"],
                      extras={"RR-BUYER": dict(authority="查单", operation_scope="查看时效",
                                              data_scope="本人订单", permissions=[""])})
        for cli, code, report in self.reports("business"):
            with self.subTest(cli=cli):
                self.assertEqual(1, code)
                self.assertIn("权限矩阵缺少操作范围", str(report))

    def test_onboarding_reports_solution_scope(self):
        for cli, code, report in model.ModelVersionTests.reports(self, "enterprise"):
            with self.subTest(cli=cli):
                self.assertIn(code, (0, 2))
                self.assertNotIn("板块", str(report))
                self.assertIn("其他方案未就绪", str(report))
