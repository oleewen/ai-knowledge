"""Library initialize and graded reset public APIs."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.platform.distribution.installation import library as i  # noqa: E402


class LibraryInstallApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="library-install-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.target = self.root / "repo"
        self.source = self.root / "meta"
        self.source.mkdir()
        layer = self.source / "application"
        (layer / "knowledge").mkdir(parents=True)
        (layer / "DESIGN.md").write_text(
            "---\nversion: 2026.12.19\n---\n# Application Design Template\n", encoding="utf-8")
        (layer / "README.md").write_text("# Application layer template\n", encoding="utf-8")
        (layer / "knowledge" / "EXAMPLE.md").write_text("# Example entity\n", encoding="utf-8")

    def _init_kwargs(self):
        return {
            "identity": "lib-app-1",
            "layer": "application",
            "source": str(self.source),
            "path_config": {
                "repo_dir": "repo",
                "doc_dir": "docs",
                "agent_root": str(self.root / "agents-home"),
                "agent_dir": ".agents",
            },
        }

    def test_public_library_apis_exist(self):
        for name in (
            "preview_initialize_library",
            "initialize_library",
            "preview_reset_library",
            "preview_seed_library",
            "reset_library",
            "seed_library",
            "verify_reset_restore",
        ):
            self.assertTrue(callable(getattr(i, name, None)), name)

    def test_initialize_writes_identity_layer_path_and_source(self):
        plan = i.preview_initialize_library(self.target, **self._init_kwargs())
        self.assertFalse(plan["writes"])
        self.assertFalse(self.target.exists())
        result = i.initialize_library(
            self.target, approve=i.approval_digest(plan), **self._init_kwargs())
        self.assertEqual(result["identity"], "lib-app-1")
        config = (self.target / ".docsconfig").read_text(encoding="utf-8")
        self.assertIn("LIBRARY_ID=lib-app-1", config)
        self.assertIn("KNOWLEDGE_TYPE=application", config)
        self.assertIn("DOC_DIR=docs", config)
        self.assertIn(f"SOURCE={self.source}", config)
        self.assertTrue((self.target / "docs" / "DESIGN.md").is_file())
        self.assertTrue((self.target / "docs" / "knowledge-links.yaml").is_file())
        self.assertEqual(
            (self.target / "docs" / "README.md").read_text(encoding="utf-8"),
            "# Application layer template\n",
        )
        self.assertIn("Application Design Template", (self.target / "docs" / "DESIGN.md").read_text(encoding="utf-8"))
        self.assertEqual(
            (self.target / "docs" / "knowledge" / "EXAMPLE.md").read_text(encoding="utf-8"),
            "# Example entity\n",
        )

    def test_initialize_refuses_non_empty_target(self):
        self.target.mkdir()
        (self.target / "keep.md").write_text("body\n", encoding="utf-8")
        with self.assertRaises(i.InstallPlanError) as caught:
            i.preview_initialize_library(self.target, **self._init_kwargs())
        self.assertIn("非空", str(caught.exception))
        self.assertEqual((self.target / "keep.md").read_text(encoding="utf-8"), "body\n")

    def test_seed_allows_existing_repo_and_keeps_other_files(self):
        self.target.mkdir()
        (self.target / "README.md").write_text("# Project\n", encoding="utf-8")
        plan = i.preview_seed_library(self.target, **self._init_kwargs())
        self.assertFalse(plan["writes"])
        self.assertFalse((self.target / ".docsconfig").exists())
        result = i.seed_library(
            self.target, approve=i.approval_digest(plan), **self._init_kwargs())
        self.assertTrue(result["writes"])
        self.assertEqual((self.target / "README.md").read_text(encoding="utf-8"), "# Project\n")
        self.assertTrue((self.target / ".docsconfig").is_file())
        self.assertTrue((self.target / "docs" / "knowledge-links.yaml").is_file())
        with self.assertRaises(i.InstallPlanError):
            i.preview_seed_library(self.target, **self._init_kwargs())

    def _seed_library(self):
        plan = i.preview_initialize_library(self.target, **self._init_kwargs())
        i.initialize_library(self.target, approve=i.approval_digest(plan), **self._init_kwargs())
        doc = self.target / "docs"
        (doc / "knowledge").mkdir(exist_ok=True)
        (doc / "knowledge" / "BODY.md").write_text("protected body\n", encoding="utf-8")
        (doc / "INDEX-GUIDE.md").write_text("generated index\n", encoding="utf-8")
        (doc / "README.md").write_text("structure readme\n", encoding="utf-8")
        (doc / "knowledge-links.yaml").write_text("links: []\n# federation-id\n", encoding="utf-8")
        slots = doc / "system-slots"
        slots.mkdir()
        (slots / "system-demo").symlink_to(doc / "knowledge")
        return doc

    def test_reset_preview_lists_impact_and_retained(self):
        doc = self._seed_library()
        plan = i.preview_reset_library(self.target, level="generated")
        self.assertFalse(plan["writes"])
        self.assertIn("INDEX-GUIDE.md", " ".join(plan["impact"]))
        retained = " ".join(plan["retained"])
        self.assertIn("identity", retained)
        self.assertIn("federation", retained)
        self.assertTrue((doc / "INDEX-GUIDE.md").is_file())

    def test_partial_reset_preserves_pending_overview(self):
        doc = self._seed_library()
        pending = doc / "knowledge/overview/notes.md"
        pending.parent.mkdir(exist_ok=True)
        pending.write_bytes(b"[U] keep\r\n")
        for level in ("generated", "structure"):
            plan = i.preview_reset_library(self.target, level=level)
            self.assertNotIn("docs/knowledge/overview", plan["impact"])
            with self.assertRaisesRegex(i.InstallPlanError, "kb-reset"):
                i.reset_library(self.target, level=level, approve=i.approval_digest(plan))
            self.assertEqual(pending.read_bytes(), b"[U] keep\r\n")

    def test_full_reset_refuses_edit_after_preview(self):
        doc = self._seed_library()
        plan = i.preview_reset_library(self.target, level="full")
        (doc / "knowledge/BODY.md").write_bytes(b"new")
        with self.assertRaises(i.InstallPlanError):
            i.reset_library(self.target, level="full", approve=i.approval_digest(plan),
                            backup=self.root / "backup", overwrite=True)
        self.assertEqual((doc / "knowledge/BODY.md").read_bytes(), b"new")

    def test_partial_reset_excludes_pending_overview(self):
        doc = self._seed_library()
        pending = doc / "knowledge/overview/notes.md"
        pending.parent.mkdir(exist_ok=True)
        pending.write_bytes(b"[U] keep\r\n")
        before = self._snapshot()
        for level in ("generated", "structure"):
            plan = i.preview_reset_library(self.target, level=level)
            self.assertNotIn("docs/knowledge/overview", plan["impact"])
            self.assertIn("docs/INDEX-GUIDE.md", plan["impact"])
            self.assertEqual(before, self._snapshot())
            with self.assertRaisesRegex(i.InstallPlanError, "kb-reset"):
                i.reset_library(self.target, level=level, approve=i.approval_digest(plan))
            self.assertEqual(before, self._snapshot())

    def _snapshot(self):
        return {
            p.relative_to(self.root): (
                p.lstat().st_mtime_ns, p.lstat().st_mode,
                p.readlink() if p.is_symlink() else p.read_bytes() if p.is_file() else None,
            )
            for p in self.root.rglob("*")
        }

    def test_approved_reset_is_read_only_even_with_backup_and_overwrite(self):
        self._seed_library()
        before = self._snapshot()
        for level in ("generated", "structure", "full"):
            plan = i.preview_reset_library(self.target, level=level)
            self.assertFalse(plan["writes"])
            self.assertEqual(before, self._snapshot())
            with self.assertRaisesRegex(i.InstallPlanError, "kb-reset"):
                i.reset_library(self.target, level=level, approve=i.approval_digest(plan),
                                backup=self.root / "backup", overwrite=True)
            self.assertEqual(before, self._snapshot())


if __name__ == "__main__":
    unittest.main()
