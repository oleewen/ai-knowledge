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
    def test_release_profile_requires_real_behavior_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            batch = Path(tmp) / "release"
            env = {**os.environ, "PYTHON": sys.executable, "TEST_PYTHON": sys.executable,
                   "KNOWLEDGE_PYTHON": sys.executable, "BASH5": "/opt/homebrew/bin/bash",
                   "TEST_JOBS": "1", "RELEASE_EVIDENCE_ROOT": str(Path(tmp) / "missing")}
            result = subprocess.run(["bash", str(RUN), "--release", "--no-integration",
                                     "--jobs", "1", "--results-dir", str(batch)],
                                    capture_output=True, text=True, cwd=ROOT, env=env)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("真实行为证据", result.stdout + result.stderr)
            report = json.loads((batch / "report.json").read_text())
            self.assertFalse(report["release_allowed"])
            self.assertEqual(report["release"]["behavior_evidence"], "NOT_RUN")
            self.assertEqual(set(report["release"]["checks"]),
                             {"full", "architecture", "install"})
            self.assertEqual((batch / "exit-code").read_text().strip(), "1")
            self.assertIn("suite\texit_code\tlog", (batch / "results.tsv").read_text())
            self.assertIn("full", result.stdout)

    def test_legacy_short_names_stay_selectable(self):
        for name in ("release", "architecture", "install", "compatibility"):
            result = subprocess.run(["bash", str(RUN), "--list", "--suite", name],
                                    capture_output=True, text=True, cwd=ROOT)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(result.stdout.strip())


if __name__ == "__main__":
    unittest.main()
