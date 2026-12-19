"""docs-upgrade package contract and publish-point alignment."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "upgrade.py"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True,
    ).stdout.strip()


class KbUpgradePackageTests(unittest.TestCase):
    def test_skill_manifest_and_entry(self):
        sys.path.insert(0, str(AGENT))
        from modules.core.development.skills import check_skill

        self.assertEqual(check_skill(ROOT), ("skill", "kb-upgrade"))
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("验收后才更新基线", text)

    def test_script_is_thin_orchestration(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("preview_library_upgrade", text)
        self.assertIn("accept_library_upgrade", text)
        self.assertNotIn("docs-upgrade.sh", text)

    def test_same_day_full_upgrade_protects_body(self):
        with tempfile.TemporaryDirectory(prefix="kb-upgrade-") as tmp:
            root = Path(tmp)
            source = root / "meta"
            library = root / "consumer"
            layer = source / "application"
            (layer / "knowledge").mkdir(parents=True)
            (layer / "DESIGN.md").write_text("---\nversion: 2026.12.01\n---\n# v1\n", encoding="utf-8")
            (layer / "README.md").write_text("# s1\n", encoding="utf-8")
            (layer / "STABLE.md").write_text("# stable-v1\n", encoding="utf-8")
            _git(source, "init", "-q", "-b", "main")
            _git(source, "config", "user.email", "t@example.com")
            _git(source, "config", "user.name", "t")
            _git(source, "add", ".")
            _git(source, "commit", "-qm", "docs-publish: version 2026.12.01")
            v1 = _git(source, "rev-parse", "HEAD")
            (layer / "README.md").write_text("# s2\n", encoding="utf-8")
            _git(source, "add", ".")
            _git(source, "commit", "-qm", "docs-publish: version 2026.12.19")
            (layer / "README.md").write_text("# s2b\n", encoding="utf-8")
            _git(source, "add", ".")
            _git(source, "commit", "-qm", "docs-publish: version 2026.12.19")
            v2b = _git(source, "rev-parse", "HEAD")
            listed = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "list", "--source", str(source)],
                check=True, capture_output=True, text=True,
            ).stdout)
            same_day = [item for item in listed if item["version"] == "2026.12.19"]
            self.assertEqual(len(same_day), 2)
            doc = library / "docs"
            (doc / "knowledge").mkdir(parents=True)
            (library / ".docsconfig").write_text(
                "LIBRARY_ID=c1\nREPO_DIR=consumer\nDOC_DIR=docs\nAGENT_ROOT=/tmp\n"
                f"AGENT_DIR=.agents\nKNOWLEDGE_TYPE=application\nSOURCE={source}\n"
                f"BASELINE_VERSION=2026.12.01\nBASELINE_COMMIT={v1}\n",
                encoding="utf-8",
            )
            (doc / "DESIGN.md").write_text("---\nversion: 2026.12.01\n---\n# local\n", encoding="utf-8")
            (doc / "README.md").write_text("# local\n", encoding="utf-8")
            (doc / "STABLE.md").write_text("# local-stable\n", encoding="utf-8")
            (doc / "knowledge" / "BODY.md").write_text("body\n", encoding="utf-8")
            (doc / "knowledge-links.yaml").write_text("links: []\n# fed\n", encoding="utf-8")
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--library", str(library),
                 "--source", str(source), "--version", "2026.12.19", "--commit", v2b, "--mode", "full"],
                check=True, capture_output=True, text=True,
            ).stdout)
            applied = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--library", str(library),
                 "--source", str(source), "--version", "2026.12.19", "--commit", v2b,
                 "--mode", "full", "--approve", preview["approval"]],
                check=True, capture_output=True, text=True,
            ).stdout)
            self.assertEqual((doc / "knowledge" / "BODY.md").read_text(encoding="utf-8"), "body\n")
            self.assertIn("# fed", (doc / "knowledge-links.yaml").read_text(encoding="utf-8"))
            self.assertIn("BASELINE_VERSION=2026.12.01", (library / ".docsconfig").read_text(encoding="utf-8"))
            self.assertEqual((doc / "README.md").read_text(encoding="utf-8"), "# s2b\n")
            self.assertEqual((doc / "STABLE.md").read_text(encoding="utf-8"), "# stable-v1\n")
            self.assertIn("# v1", (doc / "DESIGN.md").read_text(encoding="utf-8"))
            subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "accept", "--library", str(library),
                 "--approve", applied["accept_digest"]],
                check=True, capture_output=True, text=True,
            )
            self.assertIn("BASELINE_VERSION=2026.12.19", (library / ".docsconfig").read_text(encoding="utf-8"))

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "kb-upgrade" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "kb-publish" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
