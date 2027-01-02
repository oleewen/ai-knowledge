import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]


class StageContract(unittest.TestCase):
    def test_spec_boundary_and_shared_decision_identity(self):
        guide = (ROOT / "references/capabilities/specification.md").read_text()
        for term in ("独立验收", "延期", "交付", "归档", "拆为多个 Spec", "保留一个 Spec",
                     "主题", "决定编号", "修订版本", "不重复转录完整来源"):
            self.assertIn(term, guide)

    def test_external_capability_handoff_to_consumer_only(self):
        package = yaml.safe_load((ROOT / "manifest.yaml").read_text())
        template = (ROOT / package["exports"]["spec"]).read_text()
        section = template.partition("## 前置依赖与对外能力")[2].partition("## ")[0]
        self.assertIn("无前置", section)
        self.assertIn("| 提供方 | 版本 | 能力 | 消费行为 | 满足条件 | 证据 |", section)
        guides = ROOT / "references/capabilities"
        spec = (guides / "specification.md").read_text()
        for rule in ("契约样本", "实际成果", "具体链路", "仅暂停相关行为"):
            self.assertIn(rule, spec)
        preview = (guides / "tickets.md").read_text()
        dependency = preview.split("### 跨规格依赖", 1)[1].split("\n## ", 1)[0]
        self.assertIn("### 前置", dependency)
        self.assertNotIn("requirement", dependency)
        for rule in ("仅消费票", "快照", "外部票号不得写入 blocked_by", "回读"):
            self.assertIn(rule, preview)

    def test_appeal_preview_and_isolated_publication(self):
        cases = json.loads((ROOT / "evals/requirements.json").read_text())["evals"]
        plan = next(case for case in cases if case["id"] == "B04")["fixture"]
        with tempfile.TemporaryDirectory() as tmp:
            feature = Path(tmp) / "spec-appeal"
            feature.mkdir()

            def run_plan(*args):
                return subprocess.run(
                    [sys.executable, "-B", ROOT / "scripts/sdd.py", "publish", feature, *args],
                    input=json.dumps(plan), capture_output=True, text=True)

            def publish(*args):
                result = run_plan(*args)
                self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
                return json.loads(result.stdout)

            preview = publish()
            self.assertFalse((feature / "issues").exists())
            body = preview["files"]["02-execute.md"]
            dependency = body.split("### 前置\n", 1)[1].split("\n### ", 1)[0]
            for term in ("B02", "spec-refund v3", "原路退款", "C3", "到账回执", "待核实"):
                self.assertIn(term, dependency)

            snapshot = plan["tickets"][1]["snapshot"]
            snapshot["requirement"] = dependency
            rejected = run_plan()
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("业务快照仅允许", rejected.stdout)
            self.assertFalse((feature / "issues").exists())
            del snapshot["requirement"]

            publish("--approved", preview["approval"], "--authorized")
            for name in ("01-intake.md", "02-execute.md"):
                body = (feature / "issues" / name).read_text()
                self.assertEqual(body, preview["files"][name])
                self.assertEqual(yaml.safe_load(body.split("---", 2)[1])["blocked_by"], [])
                for evidence in ("spec-refund v3", "C3", "到账回执"):
                    self.assertEqual(evidence in body, name == "02-execute.md")

    def test_shared_spec_is_distributed(self):
        module = ROOT
        package = yaml.safe_load((module / "manifest.yaml").read_text())
        template = package["exports"]["spec"]
        self.assertIn(template, package["distribution"]["include"])
        meta = yaml.safe_load((module / template).read_text().split("---", 2)[1])
        self.assertEqual(meta["labels"], [])
        self.assertTrue({"feature", "baseline", "title", "date"} <= meta.keys())
        self.assertFalse({"id", "status", "blocked_by"} & meta.keys())

    def test_requirements_route_reuses_confirmed_sources(self):
        refs = ROOT / "references"
        stage = (refs / "stages/requirements.md").read_text()
        for name in ("clarification", "specification"):
            link = f"capabilities/{name}.md"
            self.assertIn(f"](../{link})", stage)
            self.assertIn(f"]({link})", (refs / "README.md").read_text())
            self.assertTrue((refs / link).is_file())
        spec = (ROOT / "assets/spec-template.md").read_text()
        self.assertIn("确认依据", spec)
        self.assertIn("受阻行为", spec)

    def test_design_handoff_from_stage_to_distributed_template(self):
        package = yaml.safe_load((ROOT / "manifest.yaml").read_text())
        template = package["exports"]["design_template"]
        self.assertIn(template, package["distribution"]["include"])
        refs = ROOT / "references"
        stage = (refs / "stages/development.md").read_text()
        self.assertIn("](../capabilities/design.md)", stage)
        guide = (refs / "capabilities/design.md").read_text()
        self.assertIn(f"](../../{template})", guide)
        draft = (ROOT / template).read_text()
        self.assertNotRegex(draft, r"U01|拟实施票|责任票|消费票|真实前置")
        for field in ("共享决定", "业务行为", "确认方式", "接口", "索引", "预期", "确认依据"):
            self.assertIn(field, draft)

        for decision in ("--skip-design-confirmation", "强制审批", "自动一致性检查",
                         "重大未决取舍", "合并确认", "未确认", "完整范围"):
            self.assertIn(decision, guide)
        self.assertNotIn("部分确认只可", stage)
