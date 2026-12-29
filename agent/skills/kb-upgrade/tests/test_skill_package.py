"""kb-upgrade package contract and publish-point alignment."""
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
            (layer / "DESIGN.md").write_text("---\nversion: 2026.12.05\n---\n# v1\n", encoding="utf-8")
            (layer / "README.md").write_text("# s1\n", encoding="utf-8")
            (layer / "STABLE.md").write_text("# stable-v1\n", encoding="utf-8")
            _git(source, "init", "-q", "-b", "main")
            _git(source, "config", "user.email", "t@example.com")
            _git(source, "config", "user.name", "t")
            for name in ("system", "solution", "company"):
                (source / name).mkdir()
                (source / name / "DESIGN.md").write_bytes((layer / "DESIGN.md").read_bytes())
            schema = Path("agent/modules/knowledge/ontology/model/schemas/definitions.json")
            (source / schema).parent.mkdir(parents=True)
            (source / schema).write_bytes((AGENT.parent / schema).read_bytes())
            _git(source, "add", ".")
            _git(source, "commit", "-qm", "docs-publish: version 2026.1020.1")
            _git(source, "commit", "--allow-empty", "-qm", "docs-publish: version 2026.12.05")
            _git(source, "commit", "--allow-empty", "-qm", "docs-publish: version 2026.12.05")
            v1 = _git(source, "rev-parse", "HEAD")
            _git(source, "mv", "company", "enterprise")
            _git(source, "mv", "solution", "business")
            for serial in (1, 2):
                for path in source.glob("*/DESIGN.md"):
                    path.write_text(f"---\nversion: 2026.1228.{serial}\n---\n# v1\n")
                (layer / "README.md").write_text("# s1\n")
                _git(source, "add", ".")
                extra = ["-m", "KB-Cutover: 1"] if serial == 1 else []
                _git(source, "commit", "-qm", f"docs-publish: version 2026.1228.{serial}", *extra)
            v2b = _git(source, "rev-parse", "HEAD")
            listed = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "list", "--source", str(source)],
                check=True, capture_output=True, text=True,
            ).stdout)
            same_day = [item for item in listed if item["version"].startswith("2026.1228.")]
            self.assertEqual(len(same_day), 2)
            doc = library / "docs"
            (doc / "knowledge").mkdir(parents=True)
            (library / ".docsconfig").write_text(
                "LIBRARY_ID=c1\nREPO_DIR=consumer\nDOC_DIR=docs\nAGENT_ROOT=/tmp\n"
                f"AGENT_DIR=.agents\nKNOWLEDGE_TYPE=application\nSOURCE={source}\n"
                f"MODEL_VERSION=definitions-1\nBASELINE_VERSION=2026.12.05\nBASELINE_COMMIT={v1}\n",
                encoding="utf-8",
            )
            (doc / "DESIGN.md").write_text("---\nversion: 2026.12.05\n---\n# local\n", encoding="utf-8")
            (doc / "README.md").write_text("# local\n", encoding="utf-8")
            (doc / "STABLE.md").write_text("# local-stable\n", encoding="utf-8")
            (doc / "knowledge" / "BODY.md").write_text("body\n", encoding="utf-8")
            (doc / "knowledge-links.yaml").write_text("links: []\n# fed\n", encoding="utf-8")
            cmd = [sys.executable, "-B", str(SCRIPT)]
            args = ["--library", str(library), "--source", str(source),
                    "--version", "2026.1228.2", "--mode", "full"]
            cfg = library / ".docsconfig"
            original = cfg.read_text()
            for bad in (original.replace(v1, ""), original.replace(str(source), str(root))):
                cfg.write_text(bad)
                self.assertNotEqual(subprocess.run(cmd + ["preview", *args], capture_output=True).returncode, 0)
            cfg.write_text(original)
            slot = doc / "application-slots"
            slot.mkdir()
            (slot / "a").symlink_to(source)
            lock = library / "manifest.lock"
            lock.write_text("keep")
            preview = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "preview", "--library", str(library),
                 "--source", str(source), "--version", "2026.1228.2", "--commit", v2b, "--mode", "full"],
                check=True, capture_output=True, text=True,
            ).stdout)
            cfg.write_text(original.replace("LIBRARY_ID=c1", "LIBRARY_ID=other"))
            stale = subprocess.run(cmd + ["apply", *args, "--approve", preview["approval"]], capture_output=True)
            self.assertNotEqual(stale.returncode, 0)
            self.assertEqual((doc / "README.md").read_text(), "# local\n")
            cfg.write_text(original)
            preview = json.loads(subprocess.check_output(cmd + ["preview", *args]))
            applied = json.loads(subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "apply", "--library", str(library),
                 "--source", str(source), "--version", "2026.1228.2", "--commit", v2b,
                 "--mode", "full", "--approve", preview["approval"]],
                check=True, capture_output=True, text=True,
            ).stdout)
            self.assertEqual((doc / "knowledge" / "BODY.md").read_text(encoding="utf-8"), "body\n")
            self.assertIn("# fed", (doc / "knowledge-links.yaml").read_text(encoding="utf-8"))
            self.assertIn("BASELINE_VERSION=2026.12.05", (library / ".docsconfig").read_text(encoding="utf-8"))
            self.assertEqual((doc / "README.md").read_text(encoding="utf-8"), "# local\n")
            self.assertEqual((doc / "STABLE.md").read_text(encoding="utf-8"), "# local-stable\n")
            self.assertEqual(lock.read_text(), "keep")
            self.assertTrue((slot / "a").is_symlink())
            self.assertEqual((Path(applied["backup"]) / ".docsconfig").read_text(), original)
            self.assertIn("2026.12.05", (doc / "DESIGN.md").read_text())
            self.assertIn("# local", (doc / "DESIGN.md").read_text(encoding="utf-8"))
            accept = cmd + ["accept", "--library", str(library), "--approve", applied["accept_digest"]]
            self.assertNotEqual(subprocess.run(accept[:-1] + ["bad"], capture_output=True).returncode, 0)
            self.assertEqual(cfg.read_text(), original)
            _git(source, "checkout", "-q", v1)
            self.assertNotEqual(subprocess.run(accept, capture_output=True).returncode, 0)
            self.assertEqual((doc / "README.md").read_text(), "# local\n")
            self.assertEqual(cfg.read_text(), original)
            _git(source, "checkout", "-q", "main")
            preview = json.loads(subprocess.check_output(cmd + ["preview", *args]))
            applied = json.loads(subprocess.check_output(cmd + ["apply", *args, "--approve", preview["approval"]]))
            cfg.write_text(original.replace("LIBRARY_ID=c1", "LIBRARY_ID=other"))
            failed = subprocess.run(accept[:-1] + [applied["accept_digest"]], capture_output=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn("LIBRARY_ID=other", cfg.read_text())
            self.assertEqual((doc / "README.md").read_text(), "# local\n")
            cfg.write_text(original)
            preview = json.loads(subprocess.check_output(cmd + ["preview", *args]))
            applied = json.loads(subprocess.check_output(cmd + ["apply", *args, "--approve", preview["approval"]]))
            added = doc / "knowledge/NEW.md"
            added.write_text("new body\n")
            failed = subprocess.run(accept[:-1] + [applied["accept_digest"]], capture_output=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertEqual(added.read_text(), "new body\n")
            self.assertEqual(cfg.read_text(), original)
            self.assertEqual((doc / "README.md").read_text(), "# local\n")
            preview = json.loads(subprocess.check_output(cmd + ["preview", *args]))
            applied = json.loads(subprocess.check_output(cmd + ["apply", *args, "--approve", preview["approval"]]))
            subprocess.run(
                [sys.executable, "-B", str(SCRIPT), "accept", "--library", str(library),
                 "--approve", applied["accept_digest"]],
                check=True, capture_output=True, text=True,
            )
            self.assertIn("BASELINE_VERSION=2026.1228.2", cfg.read_text())
            self.assertIn("BASELINE_COMMIT=" + v2b, cfg.read_text())
            self.assertEqual(lock.read_text(), "keep")
            self.assertEqual((doc / "knowledge/BODY.md").read_text(), "body\n")
            self.assertTrue((slot / "a").is_symlink())
            same = json.loads(subprocess.check_output(cmd + ["preview", *args[:-1], "incremental"]))
            self.assertEqual(same["route"], "noop")

    def test_routing_samples(self):
        samples = json.loads((ROOT / "evals" / "routing.json").read_text(encoding="utf-8"))
        self.assertTrue(any(item["expect"] == "kb-upgrade" for item in samples["samples"]))
        self.assertTrue(any(item["expect"] == "kb-publish" for item in samples["samples"]))


if __name__ == "__main__":
    unittest.main()
