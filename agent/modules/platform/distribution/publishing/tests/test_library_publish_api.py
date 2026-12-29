"""Four-layer knowledge publish point public APIs."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.distribution import publishing as p  # noqa: E402

LAYERS = ("application", "system", "business", "enterprise")


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True,
    ).stdout.strip()


class LibraryPublishApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="library-publish-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "meta"
        self.root.mkdir()
        for layer in LAYERS:
            (self.root / layer).mkdir()
            (self.root / layer / "DESIGN.md").write_text(
                f"---\nversion: 2026.12.01\n---\n# {layer}\n", encoding="utf-8")
        _git(self.root, "init", "-q", "-b", "main")
        _git(self.root, "config", "user.email", "test@example.com")
        _git(self.root, "config", "user.name", "Publish Test")
        _git(self.root, "add", ".")
        _git(self.root, "commit", "-qm", "docs-publish: version 2026.12.01")
        self.v1 = _git(self.root, "rev-parse", "HEAD")

    def test_public_library_publish_apis_exist(self):
        for name in (
            "list_library_publish_points",
            "select_library_publish_point",
            "preview_publish_library",
            "publish_library",
        ):
            self.assertTrue(callable(getattr(p, name, None)), name)

    def test_publish_point_includes_source_when_given(self):
        point = p.point(self.root, "2026.1219.1", self.v1)
        self.assertEqual(point["source"], str(self.root))
        self.assertEqual(point["marker"], "docs-publish: version 2026.1219.1")
        self.assertEqual(point["identity"], f"{self.root}@2026.1219.1@{self.v1}")

    def test_same_day_republish_points_stay_selectable(self):
        for layer in LAYERS:
            (self.root / layer / "DESIGN.md").write_text(
                f"---\nversion: 2026.12.19\n---\n# {layer}\n", encoding="utf-8")
        _git(self.root, "add", ".")
        _git(self.root, "commit", "-qm", "docs-publish: version 2026.12.19")
        first = _git(self.root, "rev-parse", "HEAD")
        (self.root / "enterprise" / "NOTE.md").write_text("same day change\n", encoding="utf-8")
        _git(self.root, "add", ".")
        _git(self.root, "commit", "-qm", "docs-publish: version 2026.12.19")
        second = _git(self.root, "rev-parse", "HEAD")
        old, current = p.history(self.root)
        self.assertFalse(current)
        self.assertEqual({p["commit"] for p in old if p["version"] == "2026.12.19"}, {first, second})
        with self.assertRaises(p.PublishingError):
            p.select_library_publish_point(self.root, "2026.12.19", commit=first)

    def test_publish_library_writes_four_layers_and_keeps_marker(self):
        plan = p.preview_publish_library(self.root, version="2026.1219.1", source=str(self.root))
        self.assertFalse(plan["writes"])
        self.assertEqual(plan["marker"], "docs-publish: version 2026.1219.1")
        result = p.publish_library(
            self.root, version="2026.1219.1", source=str(self.root),
            approve=p.library_approval_digest(plan))
        self.assertEqual(result["marker"], "docs-publish: version 2026.1219.1")
        for layer in LAYERS:
            text = (self.root / layer / "DESIGN.md").read_text(encoding="utf-8")
            self.assertIn("version: 2026.1219.1", text)
        head = _git(self.root, "rev-parse", "HEAD")
        subject = _git(self.root, "log", "-1", "--format=%s")
        self.assertEqual(subject, "docs-publish: version 2026.1219.1")
        self.assertEqual(result["commit"], head)
        self.assertNotEqual(head, self.v1)
        self.assertEqual(_git(self.root, "status", "--porcelain"), "")
        points = p.list_library_publish_points(self.root)
        self.assertTrue(any(item["commit"] == head and item["version"] == "2026.1219.1" for item in points))
        remotes = subprocess.run(
            ["git", "-C", str(self.root), "remote"], check=True, capture_output=True, text=True,
        ).stdout.strip()
        self.assertEqual(remotes, "")

    def test_publish_protection_uses_portable_worktree_identity(self):
        with self.assertRaisesRegex(p.PublishingError, "工作树"):
            p.preview_publish_library(_AGENT.parent, version="2026.1219.1")
