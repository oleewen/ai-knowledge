"""sdx-architect package: ASD allocation, design snapshot, FSD coverage."""
from __future__ import annotations

from hashlib import sha256
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "architecture.py"

ALLOCATION = (
    "### 3.1 需求规约摘要\n"
    "| 应用 | 规约文件 | 规约描述 |\n"
    "| --- | --- | --- |\n"
    "| APP-API | {pointer} | 账户能力 |\n"
)


class ArchitecturePackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "sdx-architecture"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("至少一份 FSD", text)
        self.assertIn("sdx-fsd", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("design_snapshot", text)
        self.assertIn("check_formal_delivery", text)
        self.assertNotIn("sdx-architect/", text)
        self.assertNotIn("validate-asd.sh", text)
        self.assertNotIn("def design_snapshot", text)
        self.assertNotIn("def check_formal_delivery", text)

    def _write(self, root: Path, identity: str, parent: str, body: str = "") -> Path:
        path = root / (f"fsds/{identity}.md" if identity.startswith("FSD-") else f"{identity}.md")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            f"---\nid: {identity}\nparent: {parent}\nversion: 1.0.0\nstatus: approved\n---\n{body}",
            encoding="utf-8",
        )
        return path

    def _baseline(self, root: Path, asd: Path, fsds: list[Path]) -> Path:
        sys.path.insert(0, str(AGENT))
        from modules.sdx.architecture.handoff import allocation_digest, read_artifact

        allocation, _ = allocation_digest(read_artifact(asd, "ASD"))
        payload = {
            "schema_version": 1,
            "allocation_sha256": allocation,
            "asd": {
                "path": asd.name, "id": asd.stem, "version": "1.0.0",
                "sha256": sha256(asd.read_bytes()).hexdigest(),
            },
            "prd": {
                "path": "PRD-CASE-1.md", "id": "PRD-CASE-1", "version": "1.0.0",
                "sha256": sha256((root / "PRD-CASE-1.md").read_bytes()).hexdigest(),
            },
            "fsds": [
                {
                    "path": path.relative_to(root).as_posix(), "id": path.stem, "version": "1.0.0",
                    "sha256": sha256(path.read_bytes()).hexdigest(),
                }
                for path in fsds
            ],
            "designs": [],
        }
        baseline = root / "baseline.json"
        baseline.write_text(json.dumps(payload), encoding="utf-8")
        return baseline

    def test_snapshot_and_single_service_requires_fsd(self):
        with tempfile.TemporaryDirectory(prefix="sdx-architecture-") as tmp:
            root = Path(tmp)
            asd = self._write(root, "ASD-CASE-1", "PRD-CASE-1", ALLOCATION.format(pointer="fsds/FSD-CASE-1-api.md"))
            self._write(root, "PRD-CASE-1", "SRS-CASE")
            function = self._write(root, "FSD-CASE-1-api", "ASD-CASE-1")
            snapshot = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "snapshot", "--file", str(asd)],
                check=True, capture_output=True, text=True,
            ).stdout)
            self.assertEqual(snapshot["status"], "pending")
            self.assertFalse(snapshot["writes"])
            empty = self._baseline(root, asd, [])
            blocked = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "deliver",
                 "--file", str(asd), "--baseline", str(empty)],
                check=False, capture_output=True, text=True,
            )
            self.assertNotEqual(blocked.returncode, 0)
            self.assertIn("FSD", blocked.stderr)
            ready = self._baseline(root, asd, [function])
            delivered = subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "deliver",
                 "--file", str(asd), "--baseline", str(ready)],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(delivered.returncode, 0, delivered.stderr)
            report = json.loads(delivered.stdout)
            self.assertTrue(report["ready"])

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        expects = {item["expect"] for item in samples["samples"]}
        self.assertIn("sdx-architecture", expects)
        self.assertIn("sdx-fsd", expects)
        self.assertIn("sdx-design", expects)
        self.assertTrue(any(item.get("clarify") for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
