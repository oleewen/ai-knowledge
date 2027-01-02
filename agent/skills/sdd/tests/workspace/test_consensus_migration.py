import hashlib
import tempfile
import unittest
from pathlib import Path

from scripts.lib import workspace


class ConsensusMigration(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / ".sdd"
        self.old = self.root / "decision-consensus/topic.md"
        self.new = self.root / "consensus/topic.md"
        self.active = self.root / "spec-live/design.md"
        self.link = b"[topic](../decision-consensus/topic.md#D124)"
        self.original = b"topic revision 1"
        self.sha = hashlib.sha256(self.original).hexdigest()
        self.originals = {self.old: self.sha}
        self.history = {}
        for name in [f"issues/{n:02}.md" for n in range(1, 16)] + ["joint.md", "design.md"]:
            path = self.root / "archive/spec-done" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            prefix = b"../" * len(path.parent.relative_to(self.root).parts)
            link = self.link.replace(b"../", prefix)
            content = b"v1 " + link + b" " + self.sha.encode()
            path.write_bytes(content)
            self.history[path] = hashlib.sha256(content).hexdigest()
        for path, data in ((self.old, self.original), (self.active, self.link),
                           (self.new.with_name("other.md"), b"other")):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

    def preview(self):
        return workspace.preview_consensus(self.root, originals=self.originals,
                                           history=self.history, attachments={})

    def test_consensus_preview_and_replay(self):
        plan = self.preview()
        self.assertEqual(self.active.read_bytes(), self.link)
        self.assertFalse(self.new.exists())
        self.assertEqual(plan.mapping, {"decision-consensus/topic.md": ("consensus/topic.md", self.sha)})
        self.old.rename(self.new)
        for path, data in plan.pending().items():
            path.write_bytes(data)
        self.assertEqual(self.active.read_bytes(), b"[topic](../consensus/topic.md#D124)")
        self.assertEqual(plan.pending(), {})
        for path, expected in self.history.items():
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), expected)
        self.assertEqual(workspace.replay_consensus(self.root, plan.mapping,
                         "decision-consensus/topic.md", self.sha), self.original)

    def test_consensus_conflicts_and_unverified_material_block_preview(self):
        svg = self.old.with_suffix(".svg")
        svg.write_bytes(b"attachment")
        with self.assertRaises(ValueError):
            self.preview()
        keep = {svg: "keep"}
        plan = workspace.preview_consensus(self.root, originals=self.originals,
                                           history=self.history, attachments=keep)
        self.assertNotIn("decision-consensus/topic.svg", plan.mapping)
        self.new.write_bytes(b"conflict")
        with self.assertRaises(ValueError):
            workspace.preview_consensus(self.root, originals=self.originals,
                                           history=self.history, attachments=keep)
        self.assertEqual(self.new.read_bytes(), b"conflict")
        self.assertEqual(self.old.read_bytes(), self.original)

    def test_consensus_rejects_incomplete_or_changed_evidence(self):
        with self.assertRaises(ValueError):
            workspace.preview_consensus(self.root, originals=self.originals,
                                           history={}, attachments={})
        plan = self.preview()
        self.old.rename(self.new)
        self.active.write_bytes(b"external")
        with self.assertRaises(ValueError):
            plan.pending()
        self.new.write_bytes(b"revision 2")
        with self.assertRaises(ValueError):
            workspace.replay_consensus(self.root, plan.mapping, "decision-consensus/topic.md", self.sha)
        with self.assertRaises(ValueError):
            workspace.replay_consensus(self.root, {"x": ("consensus/../consensus/topic.md", self.sha)},
                                       "x", self.sha)

    def test_consensus_interrupted_moves_resume_before_editing(self):
        extra = self.old.with_name("extra.md")
        extra.write_bytes(b"extra")
        self.originals[extra] = hashlib.sha256(b"extra").hexdigest()
        plan = self.preview()
        self.old.rename(self.new)
        self.assertEqual(plan.remaining_moves(), {extra: self.new.with_name("extra.md")})
        with self.assertRaises(ValueError):
            plan.pending()
        self.assertEqual(self.active.read_bytes(), self.link)
        self.new.rename(self.old)
        self.assertEqual(len(plan.remaining_moves()), 2)

    def test_consensus_unresolved_active_reference_blocks_switch(self):
        self.active.write_bytes(b"[missing](../decision-consensus/unknown.md)")
        with self.assertRaises(ValueError):
            self.preview()

    def test_consensus_original_revision_must_match_before_preview(self):
        self.old.write_bytes(b"already revised")
        with self.assertRaises(ValueError):
            self.preview()

    def test_consensus_navigation_has_one_evidence_authority(self):
        refs = Path(__file__).resolve().parents[2] / "references"
        commands = (refs / "commands.md").read_text()
        for heading in ("任务临时证据", "交付补录", "临时证据清理"):
            self.assertIn(f"(contracts/evidence.md#{heading})", commands)
            self.assertIn(f"## {heading}", (refs / "contracts/evidence.md").read_text())
        self.assertNotIn("scripts/sdd.py\" evidence-", commands)
        self.assertIn(".sdd/consensus/", (refs / "contracts/finish.md").read_text())

    def test_consensus_never_proposes_editing_a_hard_link_to_history(self):
        alias = self.root / "archive/spec-done/shared.md"
        alias.hardlink_to(self.active)
        self.history[alias] = hashlib.sha256(self.link).hexdigest()
        with self.assertRaises(ValueError):
            self.preview()

    def test_consensus_never_rewrites_formal_evidence(self):
        evidence = self.active.parent / "evidence/report.md"
        evidence.parent.mkdir()
        evidence.write_bytes(b"[topic](../../decision-consensus/topic.md)")
        with self.assertRaises(ValueError):
            self.preview()

    def test_preview_preserves_code_examples_beside_live_link(self):
        samples = b"~~~md\r\n" + self.link + b"\r\n~~~\r\n\r\n``" + self.link + b"`` "
        self.active.write_bytes(samples + self.link)
        self.assertEqual(self.preview().edits[self.active],
                         samples + b"[topic](../consensus/topic.md#D124)")

    def test_preview_rejects_revision_newer_than_archive_binding(self):
        revised = b"topic revision 2"
        self.old.write_bytes(revised)
        self.originals[self.old] = hashlib.sha256(revised).hexdigest()
        with self.assertRaisesRegex(workspace.WorkspaceError, "归档绑定"):
            self.preview()
        self.assertEqual(self.old.read_bytes(), revised)
        self.assertEqual(self.active.read_bytes(), self.link)
        self.assertFalse(self.new.exists())

    def test_preview_requires_manual_review_for_ambiguous_markdown(self):
        for data in (b"`" + self.link, b"~~~\n" + self.link, b"plain " + self.link[6:]):
            with self.subTest(data=data):
                self.active.write_bytes(data)
                with self.assertRaisesRegex(workspace.WorkspaceError, "人工核对"):
                    self.preview()

    def test_preview_requires_digest_next_to_each_archived_link(self):
        path = self.root / "archive/spec-done/joint.md"
        data = path.read_bytes().split(self.sha.encode())[0] + b"\nother " + self.sha.encode()
        path.write_bytes(data)
        self.history[path] = hashlib.sha256(data).hexdigest()
        with self.assertRaisesRegex(workspace.WorkspaceError, "归档绑定"):
            self.preview()

    def test_archive_plain_and_table_bindings_are_independently_verified(self):
        ref = b".sdd/decision-consensus/topic.md"
        sha = self.sha.encode()
        rows = [b"- " + ref + b" " + sha, b"| `" + ref + b"` | `" + sha + b"` | rules |"]
        path = next(iter(self.history))

        def archive(lines):
            data = b"\n".join(lines)
            path.write_bytes(data)
            self.history[path] = hashlib.sha256(data).hexdigest()

        archive([rows[1].lstrip(b"| ").replace(sha, b"0" * 64)])
        with self.assertRaisesRegex(workspace.WorkspaceError, "归档绑定"):
            self.preview()
        rows.append(rows[1].replace(b"| ", b"|"))
        rows.append(rows[0][2:])
        for start in (b"", b"|"):
            for end in (b"", b"|"):
                for space in (b"", b" ", b" \t "):
                    rows.append(start + space + b"`" + ref + b"`" + space + b"|"
                                + space + b"`" + sha + b"`" + space + end)
        archive([b"`" + ref + b"`"])
        self.preview()
        archive(rows)
        plan = self.preview()
        for row in rows:
            for invalid in (row.replace(sha, b"0" * 64), row.replace(sha, b""),
                            row.replace(b"topic", b"missing")):
                archive([*rows, invalid])
                with self.assertRaises(workspace.WorkspaceError):
                    self.preview()
        archive(rows)
        self.old.rename(self.new)
        self.assertEqual(workspace.replay_consensus(self.root, plan.mapping,
                         "decision-consensus/topic.md", self.sha), self.original)

    def test_original_keeps_directory_examples_but_blocks_live_old_links(self):
        example = b"`.sdd/decision-consensus/`\n\n~~~\ndecision-consensus/\n~~~\n"
        self.old = self.old.with_name("examples.md")
        for data in (example, example + self.link):
            self.old.write_bytes(data)
            self.originals[self.old] = hashlib.sha256(data).hexdigest()
            if data == example:
                self.assertNotIn(self.old, self.preview().edits)
            else:
                with self.assertRaises(workspace.WorkspaceError):
                    self.preview()
