"""End-to-end audit routing into kn-review and kn-index public commands."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

AGENT = Path(__file__).resolve().parents[2]
REVIEW = AGENT / "skills" / "kn-review" / "scripts" / "review.py"
INDEX = AGENT / "skills" / "kn-index" / "scripts" / "index.py"
B = "KB-22222222-2222-4222-8222-222222222222"


class KnowledgeAuditFlowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="kbl-audit-flow-")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.home = self.base / "home"
        self.workspace = self.base / "workspace"
        (self.home / ".agents").mkdir(parents=True)
        (self.home / ".agents" / "configs").write_text(
            f"WORK_SPACE={self.workspace}\n", encoding="utf-8")
        self.workspace.mkdir()
        env = patch.dict(os.environ, dict(
            HOME=str(self.home), GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1"))
        env.start()
        self.addCleanup(env.stop)

    def test_review_readonly_and_index_on_demand(self):
        repo = self.workspace / "biz"
        repo.mkdir()
        subprocess.run(
            ["git", "-C", str(repo), "-c", "user.name=test",
             "-c", "user.email=test@example.invalid", "init", "-q", "-b", "main"],
            check=True, capture_output=True, text=True)
        subprocess.run(
            ["git", "-C", str(repo), "-c", "user.name=test",
             "-c", "user.email=test@example.invalid", "remote", "add", "origin",
             "https://github.com/org/biz.git"],
            check=True, capture_output=True, text=True)
        biz = repo / "docs"
        biz.mkdir()
        data = {"schemaVersion": "1.0.0", "id": B, "name": "biz", "layer": "business"}
        (biz / "knowledge.yaml").write_text(
            yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
        entity = biz / "knowledge" / "business" / "BS-X.md"
        entity.parent.mkdir(parents=True)
        entity.write_text(
            '---\nontology:\n  id: "BS-X"\n  title: "T"\n---\n# T\n事实正文\n',
            encoding="utf-8")

        def tree(path):
            return {p.relative_to(path).as_posix(): p.read_bytes()
                    for p in path.rglob("*") if p.is_file() and ".git" not in p.parts}

        before = tree(biz)
        result = subprocess.run(
            [sys.executable, "-B", str(REVIEW), "review", "--root", str(biz),
             "--scope", "all"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertFalse(report["writes"])
        self.assertTrue(report["repairs"])
        categories = {item["category"] for item in report["repairs"]}
        self.assertIn("index", categories)
        self.assertEqual(tree(biz), before)
        self.assertFalse((biz / "INDEX-GUIDE.md").exists())

        guide = biz / "INDEX-GUIDE.md"
        preview = subprocess.run(
            [sys.executable, "-B", str(INDEX), "preview", "--repo", str(biz),
             "--doc-root", str(biz), "--kind", "ordinary", "--guide", str(guide),
             "--body", "# Map\n"],
            capture_output=True, text=True)
        self.assertEqual(preview.returncode, 0, preview.stderr)
        plan = json.loads(preview.stdout)
        self.assertTrue(plan["creates_guide"])
        applied = subprocess.run(
            [sys.executable, "-B", str(INDEX), "apply", "--repo", str(biz),
             "--doc-root", str(biz), "--kind", "ordinary", "--guide", str(guide),
             "--body", "# Map\n", "--approve", plan["approval"]],
            capture_output=True, text=True)
        self.assertEqual(applied.returncode, 0, applied.stderr)
        payload = json.loads(applied.stdout)
        self.assertTrue(payload["created"])
        self.assertTrue(guide.is_file())


if __name__ == "__main__":
    unittest.main()
