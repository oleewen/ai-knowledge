"""发行汇总入口：保留旧机器接口，缺真实评测证据时阻断。"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
RUN = ROOT / "agent/dev/testing/run.sh"


class ReleaseProfile(unittest.TestCase):
    def test_release_profile_ignores_model_reports(self):
        from agent.dev.testing.repository.release import summarize
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("full", "architecture", "install"):
                folder = root / name
                folder.mkdir()
                (folder / "report.json").write_text(json.dumps({"complete": True, "results": []}))
            for directory, allowed in (("evaluation-release", True), ("evaluation-scenarios-release", False)):
                folder = root / directory
                folder.mkdir()
                (folder / "report.json").write_text(json.dumps({"release_allowed": allowed}))
            result = summarize(root)
            self.assertTrue(result["release_allowed"])
            self.assertEqual(result["behavior_evidence"], "NOT_REQUIRED")
            self.assertNotIn("evidence", result)
            evidence_root = root / "no-model-evidence"
            evidence_root.mkdir()
            for name in ("full", "architecture", "install"):
                folder = evidence_root / name
                folder.mkdir()
                (folder / "report.json").write_text(json.dumps({"complete": True, "results": []}))
            completed = subprocess.run(
                [sys.executable, str(ROOT / "agent/dev/testing/repository/release.py"), str(evidence_root)],
                capture_output=True, text=True, cwd=ROOT, env={key: value for key, value in os.environ.items()
                                                                 if key != "CODEX_API_KEY"},
            )
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    def test_each_missing_required_check_blocks(self):
        from agent.dev.testing.repository.release import summarize
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("full", "architecture", "install"):
                folder = root / name
                folder.mkdir()
                (folder / "report.json").write_text(json.dumps({"complete": True, "results": []}))
            for missing in ("full", "architecture", "install"):
                (root / missing / "report.json").unlink()
                self.assertFalse(summarize(root)["release_allowed"])
                (root / missing / "report.json").write_text(json.dumps({"complete": True, "results": []}))

    def test_legacy_short_names_stay_selectable(self):
        for name in ("release", "architecture", "install", "compatibility"):
            result = subprocess.run(["bash", str(RUN), "--list", "--suite", name],
                                    capture_output=True, text=True, cwd=ROOT)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(result.stdout.strip())


if __name__ == "__main__":
    unittest.main()
