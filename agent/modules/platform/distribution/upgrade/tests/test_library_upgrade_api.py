"""Knowledge-library upgrade profile public APIs."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_BASH = shutil.which("bash", path="/opt/homebrew/bin:/usr/local/bin") or "bash"
_AGENT = Path(__file__).resolve().parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.platform.distribution import upgrade as u  # noqa: E402


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True,
    ).stdout.strip()


class LibraryUpgradeApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="library-upgrade-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "meta"
        self.library = self.root / "consumer"
        self._seed_source()
        self._seed_library()

    def _seed_source(self):
        layer = self.source / "application"
        (layer / "knowledge").mkdir(parents=True)
        (layer / "DESIGN.md").write_text("---\nversion: 2026.12.01\n---\n# Design v1\n", encoding="utf-8")
        (layer / "README.md").write_text("# Structure v1\n", encoding="utf-8")
        (layer / "STABLE.md").write_text("# Stable across versions\n", encoding="utf-8")
        (layer / "knowledge" / "EXAMPLE.md").write_text("# Example v1\n", encoding="utf-8")
        _git(self.source, "init", "-q", "-b", "main")
        _git(self.source, "config", "user.email", "test@example.com")
        _git(self.source, "config", "user.name", "Upgrade Test")
        _git(self.source, "add", ".")
        _git(self.source, "commit", "-qm", "docs-publish: version 2026.12.01")
        self.v1 = _git(self.source, "rev-parse", "HEAD")
        (layer / "DESIGN.md").write_text("---\nversion: 2026.12.19\n---\n# Design v2\n", encoding="utf-8")
        (layer / "README.md").write_text("# Structure v2\n", encoding="utf-8")
        _git(self.source, "add", ".")
        _git(self.source, "commit", "-qm", "docs-publish: version 2026.12.19")
        self.v2 = _git(self.source, "rev-parse", "HEAD")
        (layer / "README.md").write_text("# Structure v2 republish\n", encoding="utf-8")
        _git(self.source, "add", ".")
        _git(self.source, "commit", "-qm", "docs-publish: version 2026.12.19")
        self.v2b = _git(self.source, "rev-parse", "HEAD")

    def _seed_library(self):
        doc = self.library / "docs"
        (doc / "knowledge").mkdir(parents=True)
        (self.library / ".docsconfig").write_text(
            "LIBRARY_ID=consumer-1\nREPO_DIR=consumer\nDOC_DIR=docs\n"
            "AGENT_ROOT=/tmp\nAGENT_DIR=.agents\nKNOWLEDGE_TYPE=application\n"
            f"SOURCE={self.source}\nBASELINE_VERSION=2026.12.01\nBASELINE_COMMIT={self.v1}\n",
            encoding="utf-8",
        )
        (doc / "DESIGN.md").write_text("---\nversion: 2026.12.01\n---\n# Local design\n", encoding="utf-8")
        (doc / "README.md").write_text("# Local structure\n", encoding="utf-8")
        (doc / "STABLE.md").write_text("# Local stable customization\n", encoding="utf-8")
        (doc / "knowledge" / "BODY.md").write_text("local body stays\n", encoding="utf-8")
        (doc / "knowledge-links.yaml").write_text("links: []\n# keep-federation\n", encoding="utf-8")

    def test_public_library_upgrade_apis_exist(self):
        for name in (
            "list_library_publish_points",
            "preview_library_upgrade",
            "apply_library_upgrade",
            "accept_library_upgrade",
        ):
            self.assertTrue(callable(getattr(u, name, None)), name)

    def test_same_day_points_remain_selectable_by_commit(self):
        points = u.list_library_publish_points(self.source)
        same_day = [item for item in points if item["version"] == "2026.12.19"]
        commits = {item["commit"] for item in same_day}
        self.assertEqual(commits, {self.v2, self.v2b})
        self.assertTrue(all(item["source"] == str(self.source.resolve()) for item in same_day))

    def test_unknown_baseline_forbids_incremental(self):
        config = (self.library / ".docsconfig").read_text(encoding="utf-8")
        (self.library / ".docsconfig").write_text(
            config.replace("BASELINE_VERSION=2026.12.01\n", "").replace(f"BASELINE_COMMIT={self.v1}\n", ""),
            encoding="utf-8",
        )
        (self.library / "docs" / "DESIGN.md").write_text("---\n---\n# Local design\n", encoding="utf-8")
        with self.assertRaises(u.UpgradeError) as caught:
            u.preview_library_upgrade(
                self.library, source=self.source, version="2026.12.19",
                commit=self.v2b, mode="incremental")
        self.assertIn("增量", str(caught.exception))

    def test_same_version_allows_full_only(self):
        with self.assertRaises(u.UpgradeError) as caught:
            u.preview_library_upgrade(
                self.library, source=self.source, version="2026.12.01",
                commit=self.v1, mode="incremental")
        self.assertIn("全量", str(caught.exception))
        plan = u.preview_library_upgrade(
            self.library, source=self.source, version="2026.12.01",
            commit=self.v1, mode="full")
        self.assertEqual(plan["mode"], "full")

    def _snapshot(self, root=None):
        root = root or self.root
        return {
            p.relative_to(root): (
                p.lstat().st_mtime_ns, p.lstat().st_mode,
                p.readlink() if p.is_symlink() else p.read_bytes() if p.is_file() else None,
            )
            for p in root.rglob("*")
        }

    def test_upstream_removal_keeps_consumer_content(self):
        _git(self.source, "rm", "-q", "application/STABLE.md")
        _git(self.source, "commit", "-qm", "docs-publish: version 2026.12.20")
        options = dict(source=self.source, version="2026.12.20", mode="incremental")
        before = self._snapshot()
        plan = u.preview_library_upgrade(self.library, **options)
        self.assertIn("STABLE.md", plan["retained_removed"])
        self.assertEqual(before, self._snapshot())
        with self.assertRaisesRegex(u.UpgradeError, "kb-upgrade"):
            u.apply_library_upgrade(self.library, **options, approve=u.library_approval_digest(plan))
        self.assertEqual((self.library / "docs/STABLE.md").read_text(), "# Local stable customization\n")
        self.assertEqual(before, self._snapshot())

    def test_upgrade_rechecks_local_edits(self):
        options = dict(source=self.source, version="2026.12.19", commit=self.v2, mode="full")
        plan = u.preview_library_upgrade(self.library, **options)
        target = self.library / "docs/README.md"
        target.write_bytes(b"local edit")
        before = self._snapshot()
        with self.assertRaisesRegex(u.UpgradeError, "kb-upgrade"):
            u.apply_library_upgrade(self.library, **options, approve=u.library_approval_digest(plan))
        self.assertEqual(target.read_bytes(), b"local edit")
        self.assertEqual(before, self._snapshot())

    def test_incremental_preview_retains_paths_removed_upstream(self):
        _git(self.source, "mv", "application/STABLE.md", "retired.md")
        _git(self.source, "mv", "application/knowledge/EXAMPLE.md", "application/新版.md")
        _git(self.source, "commit", "-qm", "docs-publish: version 2026.12.20")
        options = dict(source=self.source, version="2026.12.20", mode="incremental")
        before = self._snapshot()
        plan = u.preview_library_upgrade(self.library, **options)
        self.assertEqual(plan["retained_removed"], ["STABLE.md", "knowledge/EXAMPLE.md"])
        self.assertNotIn("STABLE.md", plan["changes"])
        self.assertIn("新版.md", plan["changes"])
        self.assertEqual(before, self._snapshot())
        with self.assertRaisesRegex(u.UpgradeError, "kb-upgrade"):
            u.apply_library_upgrade(self.library, **options, approve=u.library_approval_digest(plan))
        self.assertEqual(before, self._snapshot())

    def test_approved_upgrade_cannot_write_or_stage_acceptance(self):
        before = self._snapshot()
        for mode in ("incremental", "full"):
            args = dict(source=self.source, version="2026.12.19", commit=self.v2b, mode=mode)
            plan = u.preview_library_upgrade(self.library, **args)
            self.assertFalse(plan["writes"])
            self.assertIn("README.md", plan["changes"])
            self.assertEqual("STABLE.md" in plan["changes"], mode == "full")
            self.assertEqual(before, self._snapshot())
            for apply in (u.apply_library_upgrade, u.knowledge.apply_library_upgrade):
                with self.assertRaisesRegex(u.UpgradeError, "kb-upgrade"):
                    apply(self.library, **args, approve=u.library_approval_digest(plan))
                self.assertEqual(before, self._snapshot())

    def test_legacy_shell_preview_keeps_consumer_unchanged(self):
        root = self.root.resolve()
        (root / ".agents").mkdir()
        (root / ".agents/configs").write_text(f"WORK_SPACE={root}\n")
        config = self.library / ".docsconfig"
        config.write_text(config.read_text().replace("AGENT_ROOT=/tmp", f"AGENT_ROOT={root}"))
        (self.library / "docs/DESIGN.md").write_text("version: 2026.1201.1\n")
        for version in ("2026.1201.1", "2026.1219.1"):
            for layer in ("enterprise", "business", "system", "application"):
                (self.source / layer).mkdir(exist_ok=True)
                (self.source / layer / "DESIGN.md").write_text(f"version: {version}\n")
            _git(self.source, "add", ".")
            extra = ["-m", "KB-Cutover: 1"] if version == "2026.1201.1" else []
            _git(self.source, "commit", "-qm", f"docs-publish: version {version}", *extra)

        entry = Path(__file__).resolve().parents[1] / "cli/docs-upgrade.sh"
        before = self._snapshot(self.library)
        for flag, expected in (("--list-versions", "recommended_version=2026.1219.1"),
                               ("--dry-run", "kb-upgrade")):
            result = subprocess.run([_BASH, str(entry), flag, "--meta-path", str(self.source)],
                                    cwd=self.library, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertIn(expected, result.stdout + result.stderr)
            self.assertEqual(before, self._snapshot(self.library))

    def test_legacy_shell_writes_are_disabled(self):
        cli = Path(__file__).resolve().parents[1] / "cli"
        before = self._snapshot()
        for flag in ("--apply-scaffold", "--rewrite-agent-paths"):
            result = subprocess.run(
                [_BASH, str(cli / "docs-upgrade.sh"), flag], cwd=self.library,
                capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("kb-upgrade", result.stderr)
            self.assertEqual(before, self._snapshot())
        for action in ("ensure_backup_root", "apply_scaffold", "run_rewrite_agent_paths", "finish_global"):
            result = subprocess.run(
                [_BASH, "-c", 'source "$1" && repo_abs="$PWD" doc_abs="$PWD/docs" "$2"',
                 "bash", str(cli / "lib/apply.sh"), action],
                cwd=self.library, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("kb-upgrade", result.stderr)
            self.assertEqual(before, self._snapshot())

    def test_existing_pending_upgrade_cannot_advance_baseline(self):
        pending = dict(version="2026.12.19", commit=self.v2b, source=str(self.source), mode="full")
        (self.library / ".kb-upgrade-pending.json").write_text(json.dumps(pending), encoding="utf-8")
        before = self._snapshot()
        for accept in (u.accept_library_upgrade, u.knowledge.accept_library_upgrade):
            with self.assertRaisesRegex(u.UpgradeError, "kb-upgrade"):
                accept(self.library, approve=u.library_approval_digest(pending))
            self.assertEqual(before, self._snapshot())


if __name__ == "__main__":
    unittest.main()
