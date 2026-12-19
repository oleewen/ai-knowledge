"""sdx-review package: read-only cross-stage trace and readiness."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "review.py"


class ReviewPackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "sdx-review"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("只读", text)
        self.assertIn("不修改正文", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("review_delivery", text)
        self.assertIn("scan_adrs", text)
        self.assertIn("find_conflicts", text)
        self.assertIn("validation_engine", text)
        self.assertNotIn("def review_delivery", text)
        self.assertNotIn("def scan_adrs", text)
        self.assertNotIn("apply", text.split("choices")[1][:80] if "choices" in text else text)

    def test_review_does_not_write_or_approve(self):
        with tempfile.TemporaryDirectory(prefix="sdx-review-") as tmp:
            root = Path(tmp)
            analysis = root / "ANALYSIS-CASE.md"
            original = "# Analysis\n"
            analysis.write_text(original, encoding="utf-8")
            before = {
                path.relative_to(root).as_posix(): path.read_bytes()
                for path in root.rglob("*") if path.is_file()
            }
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "review",
                 "--handoff-target", "FEATURE",
                 "--artifact", f"ANALYSIS={analysis}",
                 "--artifact", f"FEATURE={root / 'FEATURE-CASE.md'}",
                 "--required", "ANALYSIS,FEATURE"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertFalse(report["writes"])
            for key in ("scope", "conclusions", "evidence", "impact", "gaps", "suggestions"):
                self.assertIn(key, report)
            self.assertIn("FEATURE", report["gaps"])
            self.assertIn("baseline", report.get("incomplete", []))
            self.assertIn("decisions", report.get("incomplete", []))
            after = {
                path.relative_to(root).as_posix(): path.read_bytes()
                for path in root.rglob("*") if path.is_file()
            }
            self.assertEqual(after, before)

    def test_review_has_no_apply_action(self):
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "apply", "--handoff-target", "FEATURE"],
            check=False, capture_output=True, text=True,
        )
        self.assertNotEqual(result.returncode, 0)

    def test_review_reports_drift_decisions_and_incomplete_checks(self):
        with tempfile.TemporaryDirectory(prefix="sdx-review-drift-") as tmp:
            root = Path(tmp)
            analysis = root / "ANALYSIS-CASE.md"
            original = b"# Analysis\n"
            analysis.write_bytes(original)
            digest = sha256(original).hexdigest()
            baseline = root / "baseline.json"
            baseline.write_text(json.dumps({"ANALYSIS": digest}), encoding="utf-8")
            decisions = root / "decisions"
            decisions.mkdir()
            adr = decisions / "ADR-001-topic.md"
            adr.write_text("## 状态\n- Proposed\n\n## 决策\n- Keep review read-only\n", encoding="utf-8")
            before = {
                path.relative_to(root).as_posix(): path.read_bytes()
                for path in root.rglob("*") if path.is_file()
            }
            incomplete = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "review",
                 "--handoff-target", "FEATURE",
                 "--artifact", f"ANALYSIS={analysis}",
                 "--required", "ANALYSIS"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(incomplete.returncode, 0, incomplete.stderr)
            missing = json.loads(incomplete.stdout)
            self.assertIn("baseline", missing.get("incomplete", []))
            self.assertIn("decisions", missing.get("incomplete", []))
            self.assertNotEqual(missing["conclusions"], ["ready"])
            analysis.write_bytes(b"# Analysis changed\n")
            drifted = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "review",
                 "--handoff-target", "FEATURE",
                 "--artifact", f"ANALYSIS={analysis}",
                 "--required", "ANALYSIS",
                 "--baseline", str(baseline),
                 "--decisions", str(decisions),
                 "--library", "lib"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(drifted.returncode, 0, drifted.stderr)
            report = json.loads(drifted.stdout)
            self.assertFalse(report["writes"])
            self.assertIn("ANALYSIS", report.get("drift", []))
            self.assertIn("decisions", report.get("checks", {}))
            self.assertNotEqual(report["conclusions"], ["ready"])
            after = {
                path.relative_to(root).as_posix(): path.read_bytes()
                for path in root.rglob("*") if path.is_file()
            }
            before["ANALYSIS-CASE.md"] = b"# Analysis changed\n"
            self.assertEqual(after, before)
            self.assertFalse((decisions / "CONTEXT.md").exists())

    def test_review_reports_decision_conflicts(self):
        with tempfile.TemporaryDirectory(prefix="sdx-review-conflict-") as tmp:
            root = Path(tmp)
            analysis = root / "ANALYSIS-CASE.md"
            original = b"# Analysis\n"
            analysis.write_bytes(original)
            digest = sha256(original).hexdigest()
            baseline = root / "baseline.json"
            baseline.write_text(json.dumps({"ANALYSIS": digest}), encoding="utf-8")
            decisions = root / "decisions"
            decisions.mkdir()
            for number in (1, 2):
                (decisions / f"ADR-{number:03d}-topic.md").write_text(
                    "## 状态\n- Accepted\n\n## 决策\n- Keep the same live topic\n",
                    encoding="utf-8",
                )
            before = {
                path.relative_to(root).as_posix(): path.read_bytes()
                for path in root.rglob("*") if path.is_file()
            }
            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "review",
                 "--handoff-target", "FEATURE",
                 "--artifact", f"ANALYSIS={analysis}",
                 "--required", "ANALYSIS",
                 "--baseline", str(baseline),
                 "--decisions", str(decisions),
                 "--library", "lib"],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertFalse(report["writes"])
            self.assertTrue(report.get("conflicts"))
            self.assertNotEqual(report["conclusions"], ["ready"])
            after = {
                path.relative_to(root).as_posix(): path.read_bytes()
                for path in root.rglob("*") if path.is_file()
            }
            self.assertEqual(after, before)
            self.assertFalse((decisions / "CONTEXT.md").exists())

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        expects = {item["expect"] for item in samples["samples"]}
        self.assertIn("sdx-review", expects)
        self.assertIn("doc-review", expects)
        self.assertIn("kn-review", expects)
        self.assertIn("sdx-analysis", expects)


if __name__ == "__main__":
    unittest.main()
