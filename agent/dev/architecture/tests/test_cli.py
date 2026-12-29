import json
import subprocess
import tempfile
import unittest
from pathlib import Path

RUN = Path(__file__).resolve().parents[1] / "run.sh"


class AuditCLI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "tree"
        self.root.mkdir()
        (self.root / "manifest.yaml").write_text("kind: skill\nname: a\n")

    def audit(self, code, *args):
        result = subprocess.run(["bash", RUN, self.root, *args], capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stderr)
        return json.loads(result.stdout)

    def test_optional_edges_are_not_unconditional_cycles(self):
        for name, other in (("one", "two"), ("two", "one")):
            package = self.root / name
            package.mkdir()
            (package / "manifest.yaml").write_text(
                f"kind: module\nname: {name}\ncapabilities:\n  feature:\n    {other}: '[1.0.0, 2.0.0)'\n")
        self.assertEqual(self.audit(0)["findings"], [])

    def test_capability_cannot_require_its_own_package(self):
        (self.root / "manifest.yaml").write_text(
            "kind: module\nname: a\ncapabilities: {extra: {a: '[1.0.0, 2.0.0)'}}")
        self.assertEqual(self.audit(1)["new"], [
            {"rule": "REPO-01", "source": "manifest.yaml", "target": "manifest.yaml"}
        ])

    def test_clean_then_runtime_dependency(self):
        self.assertEqual(self.audit(0)["findings"], [])
        (self.root / "run").write_text("dev/testing/run.sh")
        self.assertEqual(self.audit(1)["findings"], [
            {"rule": "ARCH-03", "source": "run", "target": "dev/testing/run.sh"}
        ])


    def test_reviewed_findings_remain_visible(self):
        old = {"rule": "ARCH-03", "source": "run", "target": "dev/a"}
        baseline = self.root.parent / "baseline.json"
        baseline.write_text(json.dumps([old]))
        script = self.root / "run"
        script.write_text("dev/a")
        self.assertEqual(self.audit(0, "--baseline", baseline)["existing"], [old])
        script.write_text("dev/b dev/a")
        report = self.audit(1, "--baseline", baseline)
        new = dict(old, target="dev/b")
        self.assertEqual(report["findings"], [old, new])
        self.assertEqual(report["new"], [new])

    def test_repository_rule_for_self_dependency(self):
        (self.root / "manifest.yaml").write_text("kind: module\nname: a\ndependencies: {a: '*'}")
        self.assertEqual(self.audit(1)["new"], [
            {"rule": "REPO-01", "source": "manifest.yaml", "target": "manifest.yaml"}
        ])

    def test_duplicate_baseline_entries_are_rejected(self):
        baseline = self.root.parent / "duplicate.json"
        old = {"rule": "ARCH-03", "source": "run", "target": "dev/a"}
        baseline.write_text(json.dumps([old, old]))
        result = subprocess.run(["bash", RUN, self.root, "--baseline", baseline],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("基线", result.stderr)

    def test_symlinks_are_recorded_as_blind_spots_not_followed(self):
        outside = self.root.parent / "outside"
        outside.mkdir()
        (outside / "secret").write_text("dev/tooling/tools")
        (self.root / "linked-dir").symlink_to(outside, target_is_directory=True)
        (self.root / "linked-file").symlink_to(outside / "secret")
        report = self.audit(0)
        self.assertEqual(report["findings"], [])
        skipped = report["blind_spots"]["skipped"]
        self.assertEqual(skipped.get("linked-dir"), "directory_symlink")
        self.assertEqual(skipped.get("linked-file"), "file_symlink")
        self.assertNotIn("directory_symlinks", report["blind_spots"]["unsupported"])
        self.assertIn("file_symlinks", report["blind_spots"]["unsupported"])

    def test_skipped_inputs_are_locatable(self):
        (self.root / "binary").write_bytes(b"\xff")
        (self.root / "bad").mkdir()
        (self.root / "bad/manifest.yaml").write_text("[")
        gaps = self.audit(0)["blind_spots"]
        self.assertIn("binary", gaps["skipped"])
        self.assertIn("bad/manifest.yaml", gaps["skipped"])
        self.assertIn("dynamic_paths", gaps["unsupported"])

if __name__ == "__main__":
    unittest.main()
