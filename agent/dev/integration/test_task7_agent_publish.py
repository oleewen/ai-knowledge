"""增量任务 7：agent-publish 与按已发行组合锁复现。"""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

from release_support import ReleaseFixture, SPAN, _snapshot
from modules.platform.distribution.resolution import dump_lock

ROOT = Path(__file__).resolve().parents[3]
SKILL = ROOT / "agent/skills/agent-publish"
INSTALLER = ROOT / "agent/skills/agent-install/scripts/install.py"


class Task7AgentPublishTests(ReleaseFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.package("a", "2026.1217.1")
        self.package("b", "2026.1217.1", {"a": SPAN})
        self.commit(self.repo)
        self.plan("module:b", "2026.1217.1", record=True)
        self.package("b", "2026.1217.2", {"a": SPAN})
        self.commit(self.repo)

    def test_agent_publish_skill_declares_scope_manifest_artifact_and_git_tag(self):
        self.assertTrue((SKILL / "SKILL.md").is_file())
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        for marker in ("运行清单", "入口", "验收", "仅发布有变化的包", "Tag", "SHA-256", "releases/", "不将知识库发布", "第三方技能更新"):
            self.assertIn(marker, text)
        for rel in ("references/workflow.md", "references/gates.md", "agents/openai.yaml"):
            self.assertTrue((SKILL / rel).is_file(), rel)

    def test_release_plan_keeps_tag_artifact_format_and_only_changed_packages(self):
        plan = self.plan("module:b", "2026.1217.2")
        self.assertEqual([p["name"] for p in plan["lock"]["packages"]], ["a", "b"])
        self.assertEqual([item["name"] for item in plan["releases"]], ["b"])
        self.assertEqual(plan["releases"][0]["tag"], "modules/b/v2026.1217.2")
        self.assertEqual(plan["releases"][0]["artifact"], "releases/2026.1217.2/b")
        self.assertEqual(len(plan["releases"][0]["digest"]), 64)

    def test_release_reproduce_requires_exact_version_and_digest(self):
        plan = self.plan("module:b", "2026.1217.2", record=True)
        lock = self.root / "manifest.lock"
        lock.write_bytes(dump_lock(plan["lock"]))

        def invoke(home, action, *args):
            return subprocess.run([sys.executable, "-IB", INSTALLER,
                                   action, "--lock", lock, "--packages", "b", "--home", home, *args],
                                  capture_output=True, text=True)

        home = self.root / "home"
        home.mkdir()
        result = invoke(home, "preview")
        self.assertEqual(result.returncode, 0, result.stderr)
        result = invoke(home, "apply", "--approve", json.loads(result.stdout)["approval"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((home / ".agents/manifest.lock").read_bytes(), lock.read_bytes())
        self.assertEqual((home / ".agents/modules/b/run").read_text(), "b2026.1217.2")
        other = self.root / "other"
        other.mkdir()
        before = _snapshot(other)
        for key, value in (("version", "2026.1217.1"), ("artifact_sha256", "0" * 64)):
            bad = json.loads(dump_lock(plan["lock"]))
            bad["packages"][-1][key] = value
            lock.write_bytes(dump_lock(bad))
            result = invoke(other, "preview")
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(_snapshot(other), before)

    def test_publish_record_requires_verified_combination_and_acceptance_scope(self):
        # Skill and script expose a record writer that rejects unverified or mismatched combinations.
        record_script = SKILL / "scripts/publish.py"
        self.assertTrue(record_script.is_file())
        output = self.origin / "releases"
        before = _snapshot(output)
        record = self.plan("module:b", "2026.1217.2")
        record["acceptance"] = ["combo"]
        (self.root / "record.json").write_text(json.dumps(record), encoding="utf-8")
        result = subprocess.run([sys.executable, "-IB", record_script, "preview", "--meta", self.repo,
                                 "--record", self.root / "record.json", "--output", output],
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("发行输入包含未知字段", result.stderr)
        self.assertEqual(_snapshot(output), before)
        # The legacy inherit spelling cannot bless caller-supplied acceptance.
        inherited = subprocess.run([sys.executable, "-IB", record_script, "inherit",
                                    "--record", self.root / "record.json", "--resolve",
                                    self.root / "record.json"], capture_output=True)
        self.assertNotEqual(inherited.returncode, 0)
        self.assertEqual(_snapshot(output), before)


if __name__ == "__main__":
    unittest.main()
