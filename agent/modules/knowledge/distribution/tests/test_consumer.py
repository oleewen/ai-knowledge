"""Exercise the installed shell entry against real, isolated Git history."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


CLI = Path(__file__).resolve().parents[1] / "cli/docs-upgrade.sh"


class ShellConsumer(unittest.TestCase):
    def test_version_ten_and_reject_wrong_baseline_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / "meta"
            source.mkdir()

            def git(*args):
                return subprocess.check_output(["git", "-c", "user.name=test", "-c",
                                                "user.email=t@example.invalid", *args],
                                               cwd=source, text=True).strip()

            git("init", "-qb", "main")
            git("commit", "--allow-empty", "-qm", "docs-publish: version 2026.1020.1")
            for serial in range(1, 11):
                version = f"2026.1228.{serial}"
                for layer in ("enterprise", "application", "business", "system"):
                    (source / layer).mkdir(exist_ok=True)
                    (source / layer / "DESIGN.md").write_text(f"version: {version}\n")
                git("add", ".")
                extra = ["-m", "KB-Cutover: 1"] if serial == 1 else []
                git("commit", "-qm", f"docs-publish: version {version}", *extra)
            repo = root / "consumer"
            doc = repo / "docs"
            doc.mkdir(parents=True)
            (root / ".agents").mkdir()
            (root / ".agents/configs").write_text(f"WORK_SPACE={root}\n")
            (doc / "DESIGN.md").write_text("version: 2026.1228.9\n")
            cfg = repo / ".docsconfig"
            cfg.write_text(f"LIBRARY_ID=test\nSOURCE={source}\nAGENT_ROOT={root}\nAGENT_DIR=.agents\n"
                           "REPO_DIR=consumer\nDOC_DIR=docs\nKNOWLEDGE_TYPE=application\n"
                           f"BASELINE_VERSION=2026.1228.9\nBASELINE_COMMIT={git('rev-parse', 'HEAD')}\n")

            def run(*args):
                return subprocess.run([shutil.which("bash", path="/opt/homebrew/bin:/usr/local/bin") or shutil.which("bash"), str(CLI), "--meta-path", str(source), *args],
                                      cwd=repo, capture_output=True, text=True)

            result = run("--list-versions")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("recommended_version=2026.1228.10", result.stdout)
            self.assertNotIn("2026.1020.1", result.stdout)
            rejected = run("--dry-run")
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("基线", rejected.stdout + rejected.stderr)
            cfg.write_text(cfg.read_text().replace(git("rev-parse", "HEAD"), git("rev-parse", "HEAD~1")))
            applied = run("--apply-scaffold", "--batch", "root")
            self.assertEqual(applied.returncode, 0, applied.stderr + applied.stdout)
            self.assertEqual((doc / "DESIGN.md").read_text(), "version: 2026.1228.9\n")
