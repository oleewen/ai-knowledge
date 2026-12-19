"""Knowledge-library upgrade profile public APIs."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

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

    def test_upgrade_protects_body_and_federation_and_waits_for_acceptance(self):
        plan = u.preview_library_upgrade(
            self.library, source=self.source, version="2026.12.19",
            commit=self.v2b, mode="full")
        applied = u.apply_library_upgrade(
            self.library, source=self.source, version="2026.12.19",
            commit=self.v2b, mode="full", approve=u.library_approval_digest(plan))
        self.assertFalse(applied["baseline_updated"])
        self.assertEqual(
            (self.library / "docs" / "knowledge" / "BODY.md").read_text(encoding="utf-8"),
            "local body stays\n",
        )
        self.assertIn("keep-federation", (self.library / "docs" / "knowledge-links.yaml").read_text(encoding="utf-8"))
        self.assertIn("BASELINE_VERSION=2026.12.01", (self.library / ".docsconfig").read_text(encoding="utf-8"))
        self.assertEqual(
            (self.library / "docs" / "README.md").read_text(encoding="utf-8"),
            "# Structure v2 republish\n",
        )
        self.assertEqual(
            (self.library / "docs" / "STABLE.md").read_text(encoding="utf-8"),
            "# Stable across versions\n",
        )
        accepted = u.accept_library_upgrade(self.library, approve=applied["accept_digest"])
        self.assertTrue(accepted["baseline_updated"])
        self.assertIn("BASELINE_VERSION=2026.12.19", (self.library / ".docsconfig").read_text(encoding="utf-8"))
        self.assertIn(self.v2b, (self.library / ".docsconfig").read_text(encoding="utf-8"))

    def test_incremental_only_rewrites_files_changed_since_baseline(self):
        plan = u.preview_library_upgrade(
            self.library, source=self.source, version="2026.12.19",
            commit=self.v2b, mode="incremental")
        self.assertEqual(plan["mode"], "incremental")
        applied = u.apply_library_upgrade(
            self.library, source=self.source, version="2026.12.19",
            commit=self.v2b, mode="incremental", approve=u.library_approval_digest(plan))
        self.assertEqual(applied["mode"], "incremental")
        self.assertEqual(
            (self.library / "docs" / "README.md").read_text(encoding="utf-8"),
            "# Structure v2 republish\n",
        )
        self.assertIn("# Design v2", (self.library / "docs" / "DESIGN.md").read_text(encoding="utf-8"))
        self.assertEqual(
            (self.library / "docs" / "STABLE.md").read_text(encoding="utf-8"),
            "# Local stable customization\n",
        )
        self.assertNotEqual(plan.get("changes"), u.preview_library_upgrade(
            self.library, source=self.source, version="2026.12.19",
            commit=self.v2b, mode="full")["changes"])
        self.assertEqual(
            (self.library / "docs" / "knowledge" / "BODY.md").read_text(encoding="utf-8"),
            "local body stays\n",
        )
        self.assertIn("BASELINE_VERSION=2026.12.01", (self.library / ".docsconfig").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
