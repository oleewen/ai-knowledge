"""Federation package tests: manifest codec, link paths, ordered locks and plans."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.federation import manifest, links  # noqa: E402
from modules.knowledge.federation import operations  # noqa: E402


def _workspace(root: Path) -> Path:
    (root / "agents" / "configs").parent.mkdir(parents=True, exist_ok=True)
    (root / "agents").mkdir(parents=True, exist_ok=True)
    (root / "agents" / "configs").write_text(f"WORK_SPACE={root}\n", encoding="utf-8")
    return root


class ManifestApiTests(unittest.TestCase):
    def test_parse_render_roundtrip(self):
        text = (
            "links:\n"
            "  - type: dependency\n"
            '    repository: "https://github.com/a/b.git"\n'
            '    path: "${WORK_SPACE}/b"\n'
            '    dir: "docs"\n'
            '    name: "b"\n'
            '    label: "b"\n'
            '    target_layer: "system"\n'
            '    entity_ids: ["SYS-A"]\n'
        )
        entries = manifest.parse_entries(text)
        self.assertEqual(entries[0]["entity_ids"], ["SYS-A"])
        self.assertEqual(manifest.parse_entries(manifest.render(entries)), entries)

    def test_strict_errors(self):
        with self.assertRaises(ValueError):
            manifest.parse("links: []\nlinks: []\n")
        with self.assertRaises(ValueError):
            manifest.parse("links:\n  - type: meta\n    unknown: x\n")
        with self.assertRaises(ValueError):
            manifest.parse_entries(
                "links:\n  - type: dependency\n    repository: x\n    path: y\n    dir: z\n"
                "    name: n\n    target_layer: system\n    entity_ids: [bad id]\n"
            )


class LinkPathTests(unittest.TestCase):
    def test_resolve_and_workspace_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _workspace(Path(tmp).resolve())
            doc = root / "docs"
            doc.mkdir()
            (root / ".docsconfig").write_text(
                f"AGENT_ROOT={root}\nAGENT_DIR=agents\nREPO_DIR=repo\nDOC_DIR=docs\nKNOWLEDGE_TYPE=system\n",
                encoding="utf-8",
            )
            base = links.resolve_link_path(doc, "${WORK_SPACE}/target")
            self.assertEqual(base, (root / "target"))
            with self.assertRaises(ValueError):
                links.resolve_link_path(doc, "${WORK_SPACE}/../escape")

    def test_web_base(self):
        self.assertEqual(
            links.web_base_from_repo("git@github.com:o/r.git", "docs"),
            "https://github.com/o/r/blob/main/docs",
        )
        self.assertIsNone(links.web_base_from_repo("unknown-host", "docs"))


class OperationsApiTests(unittest.TestCase):
    def test_plan_preview_zero_write_then_apply(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            plan = operations.Plan(root, [root], "test")
            target = root / "knowledge-links.yaml"
            plan.file(target, "planned\n")
            plan.execute(dry_run=True)
            self.assertFalse(target.exists())
            result = plan.execute()
            self.assertEqual([item["status"] for item in result], ["written"])
            self.assertEqual(target.read_text(encoding="utf-8"), "planned\n")

    def test_fingerprint_conflict_rejects_and_keeps_external_edit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            target = root / "knowledge-links.yaml"
            target.write_text("base\n", encoding="utf-8")
            plan = operations.Plan(root, [root], "test")
            plan.file(target, "planned\n")
            target.write_text("external\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                plan.execute()
            self.assertEqual(target.read_text(encoding="utf-8"), "external\n")

    def test_symlink_slot_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            slot = root / "system-slots" / "system-a"
            target = root / "a"
            target.mkdir()
            plan = operations.Plan(root, [root], "link")
            plan.symlink(slot, str(target))
            plan.execute()
            self.assertTrue(slot.is_symlink())
            self.assertEqual(slot.resolve(), target)

    def test_no_operation_journal_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            plan = operations.Plan(root, [root], "test")
            plan.file(root / "x.yaml", "x\n")
            plan.execute()
            self.assertFalse((root / "governance").exists())
            self.assertIsNone(plan.journal)


if __name__ == "__main__":
    unittest.main()


class ContextApiTests(unittest.TestCase):
    def test_resolve_layer_and_snapshot_change_detection(self):
        from modules.knowledge.federation import _context

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            (base / "agents" / "configs").parent.mkdir(parents=True, exist_ok=True)
            (base / "agents").mkdir(exist_ok=True)
            (base / "agents" / "configs").write_text(f"WORK_SPACE={base}\n", encoding="utf-8")
            repo = base / "repo"
            docs = repo / "docs"
            docs.mkdir(parents=True)
            (repo / ".docsconfig").write_text(
                f"AGENT_ROOT={base}\nAGENT_DIR=agents\nREPO_DIR=repo\nDOC_DIR=docs\nKNOWLEDGE_TYPE=system\n",
                encoding="utf-8",
            )
            snap = _context.Snapshot()
            ctx = _context.resolve(docs, str(docs), snapshot=snap)
            self.assertEqual(ctx["layer"], "system")
            self.assertEqual(Path(ctx["bundle"]), docs)
            (docs / "new.md").write_text("hello", encoding="utf-8")
            snap.observe_optional(docs / "new.md")
            self.assertEqual(snap.changed(), [])
            (docs / "new.md").write_text("changed", encoding="utf-8")
            self.assertIn(str((docs / "new.md").resolve()), snap.changed())
