"""Exercise instruction migration against real inventory in an isolated home."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import migration_instructions as instructions
import migration_plan

OLD = "rules/coding/java-guidelines.md"
NEW = "modules/core/engineering/contracts/coding/java-guidelines.md"


class InstructionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.store = self.home / ".agents"
        self.agent = self.home / "repo/agent"
        data = (SCRIPTS.parents[2] / NEW).read_bytes()
        for path in (self.store / OLD, self.store / NEW, self.agent / NEW):
            path.parent.mkdir(parents=True)
            path.write_bytes(data)
        manifest = self.store / ".agent-install/manifests/rules"
        manifest.mkdir(parents=True)
        owner = migration_plan._owner(self.agent / "rules")
        (manifest / f"{owner}.manifest").write_text("# agent-install manifest v1\ncoding\n")
        self.doc = self.home / ".codex/AGENTS.md"
        self.doc.parent.mkdir()
        self.original = f"定制 '~/.agents/{OLD}'\r\n$HOME/.agents/{OLD}\n".encode()
        self.doc.write_bytes(self.original)
        self.doc.chmod(0o640)

    def preview(self, **kwargs):
        plan = migration_plan.build_plan(self.store, self.agent, home=self.home, **kwargs)
        return json.loads(json.dumps(instructions.preview(plan, self.store, self.home)))

    def test_preview_lists_each_change_and_stable_backup_without_writing(self):
        result = self.preview()
        self.assertEqual(result, self.preview())
        self.assertEqual([str(self.doc)], result["migrated"])
        self.assertEqual([(OLD, NEW), (OLD, NEW)],
                         [(r["old"], r["new"]) for r in result["replace"]])
        self.assertEqual(self.original, self.doc.read_bytes())
        self.assertFalse(Path(result["backup"][str(self.doc)]).exists())

    def test_partial_changes_do_not_release_unresolved_consumers(self):
        unknown = ["scripts/tools/skill-drift-check.sh", "protocols/old/git.md",
                   "layouts/old.md", OLD + ".custom"]
        tail = " ".join("~/.agents/" + ref for ref in unknown)
        self.doc.write_bytes(self.original + f"{tail} /other/{OLD} ~/.agents/{OLD}/".encode())
        result = self.preview()
        self.assertEqual([], result["migrated"])
        self.assertEqual(2, len(result["replace"]))
        self.assertEqual(unknown + [OLD, OLD], [r["old"] for r in result["keep"]])

    def test_apply_and_rollback_preserve_bytes_permissions_and_backup(self):
        tail = b"\xff ~/.agents/scripts/unknown.sh\r"
        self.doc.write_bytes(self.original + tail)
        before = migration_plan.snapshot(self.doc)
        result = self.preview()
        instructions.apply(result)
        self.assertEqual(self.original.replace(OLD.encode(), NEW.encode()) + tail,
                         self.doc.read_bytes())
        self.assertEqual(0o640, self.doc.stat().st_mode & 0o777)
        backup = Path(result["backup"][str(self.doc)])
        self.assertEqual(self.original + tail, backup.read_bytes())
        self.assertEqual({}, self.preview()["backup"])
        instructions.rollback(result)
        self.assertEqual(before, migration_plan.snapshot(self.doc))
        self.assertTrue(backup.exists())

    def test_second_backup_collision_prevents_all_writes(self):
        other = self.home / "CLAUDE.md"
        other.write_bytes(self.original)
        result = self.preview()
        collision = Path(list(result["backup"].values())[-1])
        collision.write_bytes(b"private")
        with self.assertRaises(OSError):
            instructions.apply(result)
        self.assertEqual(b"private", collision.read_bytes())
        for path in (other, self.doc):
            self.assertEqual(self.original, path.read_bytes())

    def test_partial_release_requires_every_occurrence_and_no_covering_directory(self):
        for suffix, allowed in (("~/.agents/scripts/unknown.sh", True),
                                (f"/other/{OLD}", False), ("~/.agents/rules/coding/", False)):
            with self.subTest(suffix=suffix):
                self.doc.write_bytes(self.original + suffix.encode())
                result = self.preview()
                self.assertEqual([], result["migrated"])
                self.assertEqual([[str(self.doc), OLD]] if allowed else [], result["migrated_refs"])

    def test_complete_rules_directory_and_unrelated_language_glob(self):
        root = "modules/core/engineering/contracts"
        names = set()
        for old, (new, *_) in migration_plan.HISTORY.items():
            if not old.startswith("rules/"):
                continue
            names.add(old.split("/")[1])
            for path in (self.store / old, self.agent / new, self.store / new):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes((SCRIPTS.parents[2] / new).read_bytes())
        manifest = next((self.store / ".agent-install/manifests/rules").glob("*.manifest"))
        manifest.write_text("# agent-install manifest v1\n" + "\n".join(sorted(names)) + "\n")
        suffix = " ~/.claude/rules/{python,web}/\nrules/   — Project rules\nscripts/  — Tools"
        self.doc.write_text("~/.agents/rules/" + suffix)
        import hashlib
        conventions = "rules/CONVENTIONS.md"
        digest = hashlib.sha256((self.store / conventions).read_bytes()).hexdigest()
        override = {conventions: (root + "/CONVENTIONS.md", digest)}
        with patch.dict(migration_plan.HISTORY, override):
            result = self.preview()
        self.assertEqual(6, len(result["migrated_refs"]))
        instructions.apply(result)
        self.assertEqual("~/.agents/" + root + "/" + suffix, self.doc.read_text())
        instructions.rollback(result)
        (self.store / "rules/private").touch()
        with patch.dict(migration_plan.HISTORY, override):
            self.assertFalse(self.preview()["replace"])

    def test_external_edit_before_apply_and_after_apply_is_not_overwritten(self):
        result = self.preview()
        self.doc.write_bytes(b"external")
        with self.assertRaises(RuntimeError):
            instructions.apply(result)
        self.assertEqual(b"external", self.doc.read_bytes())
        self.doc.write_bytes(self.original)
        result = self.preview()
        instructions.apply(result)
        self.doc.write_bytes(b"later")
        with self.assertRaises(RuntimeError):
            instructions.rollback(result)
        self.assertEqual(b"later", self.doc.read_bytes())
        self.assertEqual(self.original, Path(result["backup"][str(self.doc)]).read_bytes())

    def test_planned_target_required_before_and_after_switch(self):
        target = self.store / NEW
        target.write_bytes(b"previous")
        planned = {NEW: self.agent / NEW}
        result = self.preview(planned=planned)
        self.assertEqual([str(self.doc)], result["migrated"])
        with self.assertRaises(RuntimeError):
            instructions.apply(result)
        self.assertEqual(self.original, self.doc.read_bytes())
        target.write_bytes((self.agent / NEW).read_bytes())
        replace = os.replace

        def drift(src, dest):
            replace(src, dest)
            target.write_bytes(b"external")

        with patch("os.replace", side_effect=drift), self.assertRaises(RuntimeError):
            instructions.apply(self.preview(planned=planned))
        self.assertEqual(self.original, self.doc.read_bytes())
        self.assertEqual(b"external", target.read_bytes())

    def test_dynamic_suffixes_and_other_stores_are_not_exact_matches(self):
        refs = [f"~/.agents/{OLD}{suffix}" for suffix in ("*", "$variant", "+draft", "%20x")]
        refs.append(f"/elsewhere/.agents/{OLD}")
        self.doc.write_text(" ".join(refs))
        result = self.preview()
        self.assertFalse(result["replace"])
        self.assertEqual(len(refs), len(result["keep"]))
        self.assertFalse(result["migrated_refs"])

    def test_concurrent_edit_stops_next_write_and_restores_earlier_doc(self):
        for name in ("AGENTS.md", "CLAUDE.md"):
            (self.home / name).write_bytes(self.original)
        result = self.preview()
        first, second, third = map(Path, result["backup"])
        untouched = third.stat().st_ino
        replace = os.replace

        def edit(src, dest):
            replace(src, dest)
            if dest == second:
                second.write_bytes(b"external")

        with patch("os.replace", side_effect=edit), self.assertRaisesRegex(RuntimeError, "conflict"):
            instructions.apply(result)
        self.assertEqual(self.original, first.read_bytes())
        self.assertEqual(b"external", second.read_bytes())
        self.assertEqual(untouched, third.stat().st_ino)

    def test_backup_changed_during_switch_is_reported_and_never_restored(self):
        result = self.preview()
        backup = Path(result["backup"][str(self.doc)])
        replace = os.replace

        def edit_backup(src, dest):
            replace(src, dest)
            backup.write_bytes(b"external")

        with patch("os.replace", side_effect=edit_backup), self.assertRaisesRegex(RuntimeError, "conflict"):
            instructions.apply(result)
        self.assertEqual(b"external", backup.read_bytes())
        self.assertEqual(self.original.replace(OLD.encode(), NEW.encode()), self.doc.read_bytes())
