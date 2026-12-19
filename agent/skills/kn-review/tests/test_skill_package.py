"""kn-review package contract: read-only fact review, no writes."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "review.py"


class KnReviewPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "kn-review"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("只读", text)
        self.assertIn("不执行变更", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("review_knowledge", text)
        self.assertIn("inspect", text)
        self.assertIn("federation_check.check", text)
        self.assertIn("validate_docs", text)
        self.assertIn("review_validators", text)
        self.assertIn("run_checks", text)
        self.assertNotIn("required_capabilities", text)
        self.assertNotIn("hasattr(validation_engine", text)
        self.assertNotIn("docs-revise", text)
        self.assertNotIn("def review_knowledge", text)

    def test_review_does_not_write(self):
        with tempfile.TemporaryDirectory(prefix="kn-review-") as tmp:
            root = Path(tmp)
            target = root / "knowledge" / "fact.md"
            target.parent.mkdir()
            original = "# Fact\n\nbody\n"
            target.write_text(original, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "review", "--root", str(root), "--scope", "facts"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertFalse(report["writes"])
            for key in ("scope", "issues", "basis", "impact", "suggestions"):
                self.assertIn(key, report)
            self.assertEqual(target.read_text(encoding="utf-8"), original)
            basis = " ".join(str(item) for item in report["basis"])
            for surface in ("governance", "instance", "federation", "ontology", "validation"):
                self.assertIn(surface, basis)
            self.assertTrue(report["issues"])

    def test_review_all_runs_real_readonly_checks(self):
        with tempfile.TemporaryDirectory(prefix="kn-review-all-") as tmp:
            root = Path(tmp)
            entity = root / "knowledge" / "fact.md"
            entity.parent.mkdir()
            original = "# Fact\n\nbody\n"
            entity.write_text(original, encoding="utf-8")
            (root / "knowledge-links.yaml").write_text(
                "links:\n"
                "  - type: child\n"
                '    repository: "https://example.invalid/child.git"\n'
                '    path: "child"\n    dir: "docs"\n    name: "child"\n    label: "child"\n',
                encoding="utf-8",
            )
            before = {
                path.relative_to(root).as_posix(): path.read_bytes()
                for path in root.rglob("*") if path.is_file()
            }
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "review", "--root", str(root), "--scope", "all"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertFalse(report["writes"])
            for key in ("scope", "issues", "basis", "impact", "suggestions"):
                self.assertIn(key, report)
            basis = " ".join(str(item) for item in report["basis"])
            for surface in ("governance", "instance", "federation", "ontology", "validation"):
                self.assertIn(surface, basis)
            issues_text = json.dumps(report["issues"], ensure_ascii=False)
            self.assertTrue(report["issues"], issues_text)
            self.assertNotIn("capabilities", json.dumps(report.get("composed") or {}, ensure_ascii=False))
            after = {
                path.relative_to(root).as_posix(): path.read_bytes()
                for path in root.rglob("*") if path.is_file()
            }
            self.assertEqual(after, before)

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "kn-review" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "kn-build" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
