"""B27. Public rehearsal API against c548dc7f shell records, without Git at discovery."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml

from dev.tooling.offline_distribution import Rehearsal
from modules.platform.distribution.installation import managed
from modules.platform.distribution.resolution import v2


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())


def legacy(home, archive, cli=False, missing=False):
    store = home / ".agents"
    package = store / "skills/probe"
    manifest = dict(schema_version=1, name="probe", kind="skill", version="2026.12.19.1",
                    exports={"entry": "SKILL.md"}, distribution={"include": ["manifest.yaml", "SKILL.md"]})
    if missing:
        manifest["dependencies"] = {"lost": ">=2026.12.19.1,<2027.01.01.1"}
    put(package / "manifest.yaml", yaml.safe_dump(manifest).encode())
    put(package / "SKILL.md", b"---\nname: probe\n" + (b"cli: [demo]\n" if cli else b"") + b"---\nold")
    files = {p.name: sha256(p.read_bytes()).hexdigest() for p in package.iterdir()}
    for path in package.iterdir():
        put(archive / "skills/probe" / path.name, path.read_bytes())
    artifact = sha256(b"package\0" + files["manifest.yaml"].encode())
    for name in sorted(files):
        artifact.update(b"\0" + name.encode() + b"\0" + bytes.fromhex(files[name]))
    row = dict(name="probe", kind="skill", version=manifest["version"],
               manifest_digest=files["manifest.yaml"], artifact_digest=artifact.hexdigest(),
               target="skills/probe", source=str(archive / "skills/probe"))
    put(home / managed.STATE, dict(version=1, roots=["probe"], packages=[
        dict(row, files=files, store_path="skills/probe")]))
    put(home / managed.LEGACY[0], dict(version=1, packages=[row]))
    raw = (f'packages:\n  - kind: skill\n    name: probe\n    version: "2026.12.19.1"\n'
           f'    digest: "{artifact.hexdigest()}"\n    manifest_digest: "{files["manifest.yaml"]}"\n').encode()
    put(home / managed.LOCK, raw)
    put(home / managed.LEGACY[1], dict(version=1, agents=["codex"], lock="manifest.lock",
        lock_sha256=sha256(raw).hexdigest(), packages=[
            dict(name="probe", version=row["version"], artifact_digest=artifact.hexdigest())]))
    put(home / managed.CONFIG, b"WORK_SPACE=~/custom\n")
    link = home / ".codex/skills/probe"
    link.parent.mkdir(parents=True)
    link.symlink_to(package)


class OfflineDistribution(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name).resolve()
        self.runbook = Rehearsal(self.repo)
        self.home = self.runbook.home
        self.archive = self.repo / "archive/agent"
        legacy(self.home, self.archive)
        self.skill = self.repo / "agent/skills/probe"
        put(self.skill / "manifest.yaml", dict(schema=2, name="probe", kind="skill",
            version="2026.1228.1", contract="1.0.0", exports={"entry": "SKILL.md"},
            distribution={"include": ["manifest.yaml", "SKILL.md"]}))
        put(self.skill / "SKILL.md", b"---\nname: probe\n---\nnew")

    def test_switch_and_restore(self):
        old = {p: p.read_bytes() for p in self.home.rglob("*") if p.is_file()}
        link = self.home / ".codex/skills/probe"
        target = os.readlink(link)
        approval = self.runbook.prepare(self.repo, archive=self.archive)
        self.runbook.switch(approval)
        active = self.runbook.home
        state = managed.read(active)
        self.assertEqual(state["lock"]["roots"], [dict(kind="skill", name="probe", constraint=None)])
        self.assertEqual((active / ".codex/skills/probe/SKILL.md").read_bytes(), (self.skill / "SKILL.md").read_bytes())
        self.assertEqual((active / managed.CONFIG).read_bytes(), b"WORK_SPACE=~/custom\n")
        self.runbook.restore()
        self.assertEqual(self.runbook.home, self.home)
        self.assertEqual(os.readlink(link), target)
        self.assertEqual(old, {p: p.read_bytes() for p in self.home.rglob("*") if p.is_file()})

    def test_unowned_or_inconsistent_history_stops_before_staging(self):
        for path in ("unknown", ".agents/skills/probe/SKILL.md", managed.LOCK,
                     managed.LEGACY[0], managed.LEGACY[1], managed.STATE):
            with self.subTest(path=path):
                p = self.home / path
                saved = p.read_bytes() if p.exists() else None
                put(p, {})
                with self.assertRaises(ValueError):
                    self.runbook.prepare(self.repo, archive=self.archive)
                self.assertEqual(self.runbook.home, self.home)
                self.assertFalse(self.runbook.new.exists())
                if saved is None:
                    p.rename(self.repo / "withheld")
                else:
                    put(p, saved)

    def test_cli_needs_separate_receipt_and_retains_old_binding(self):
        book = Rehearsal(self.repo)
        legacy(book.home, self.archive, cli=True)
        tool = book.home / ".codex/cli/demo/bin/demo"
        data = b"#!/bin/sh\necho original\n"
        put(tool, data)
        tool.chmod(0o755)
        put(self.skill / "SKILL.md", b'---\nname: probe\ncli: {demo: "[1.0.0, 2.0.0)"}\n---\n')
        def provider(**ctx):
            return [v2.CliCandidate(**ctx, name="demo", version="1.0.0", artifact=b"print(42)")]

        with self.assertRaisesRegex(ValueError, "CLI"):
            book.prepare(self.repo, archive=self.archive, cli=provider)
        receipt = {"demo": {"bin/demo": sha256(data).hexdigest()}}
        approval = book.prepare(self.repo, archive=self.archive, cli=provider, receipts=receipt)
        book.switch(approval)
        entry = managed.cli_path(book.home, "probe", "demo")
        self.assertEqual(subprocess.check_output([entry], env={"HOME": str(book.home)}), b"42\n")
        book.restore()
        self.assertEqual(subprocess.check_output([tool], env={"HOME": str(book.home)}), b"original\n")

    def test_failed_acceptance_rolls_back_and_retries(self):
        book = self.runbook
        approval = book.prepare(self.repo, archive=self.archive)
        with self.assertRaises(ValueError):
            book.switch("wrong")
        def fail(active):
            self.assertEqual(managed.read(active)["schema"], 2)
            raise RuntimeError("acceptance failed")

        with self.assertRaisesRegex(RuntimeError, "acceptance failed"):
            book.switch(approval, verify=fail)
        self.assertEqual(book.home, self.home)
        self.assertIn("rollback", (book.root / "events").read_text())
        book.switch(approval)
        book.restore()
        book.restore()
        self.assertEqual(book.home, self.home)

    def test_external_edit_preserves_both_versions(self):
        book = self.runbook
        approval = book.prepare(self.repo, archive=self.archive)
        def edit(active):
            put(active / "foreign", b"local")
            raise RuntimeError("stop")

        with self.assertRaisesRegex(ValueError, "foreign"):
            book.switch(approval, verify=edit)
        with self.assertRaisesRegex(ValueError, "foreign"):
            book.restore()
        with self.assertRaisesRegex(ValueError, "恢复"):
            _ = book.home
        self.assertEqual((book.new / "foreign").read_bytes(), b"local")
        self.assertTrue((self.home / managed.LEGACY[0]).is_file())

    def test_changed_snapshot_cannot_be_approved_or_restored(self):
        book = self.runbook
        approval = book.prepare(self.repo, archive=self.archive)
        put(self.home / managed.CONFIG, b"local")
        with self.assertRaisesRegex(ValueError, "configs"):
            book.switch(approval)
        self.assertEqual(book.home, self.home)

    def test_history_is_required_even_with_consistent_local_records(self):
        put(self.archive / "skills/probe/SKILL.md", b"different")
        with self.assertRaisesRegex(ValueError, "历史"):
            self.runbook.prepare(self.repo, archive=self.archive)
        self.assertFalse(self.runbook.new.exists())

    def test_link_to_wrong_tree_is_not_owned(self):
        link = self.home / ".codex/skills/probe"
        link.rename(self.repo / "saved")
        link.symlink_to(self.archive / "skills/probe")
        with self.assertRaisesRegex(ValueError, ".codex/skills/probe"):
            self.runbook.prepare(self.repo, archive=self.archive)
        self.assertTrue(link.is_symlink())

    def test_replay_can_remove_explicit_root_offline(self):
        book = self.runbook
        approval = book.prepare(self.repo, archive=self.archive)
        replay = book.root / "replay"
        request = managed.Remove((("skill", "probe"),))
        managed.apply(replay, request, managed.preview(replay, request).digest)
        self.assertIsNone(managed.read(replay))
        self.assertFalse((replay / ".codex/skills/probe").is_symlink())
        book.switch(approval)
        self.assertEqual(managed.read(book.home)["schema"], 2)
        book.restore()

    def test_candidate_modified_before_switch_is_rejected(self):
        book = self.runbook
        approval = book.prepare(self.repo, archive=self.archive)
        put(book.new / managed.LOCK, b"other")
        with self.assertRaisesRegex(ValueError, "manifest.lock"):
            book.switch(approval)
        self.assertEqual(book.home, self.home)

    def test_unowned_candidate_injected_while_loading_is_rejected(self):
        def provider(**context):
            put(self.runbook.new / "foreign", b"unowned")
            return []

        with self.assertRaisesRegex(ValueError, "foreign"):
            self.runbook.prepare(self.repo, archive=self.archive, cli=provider)
        self.assertEqual(self.runbook.home, self.home)

    def test_incomplete_legacy_closure_is_not_silently_replaced(self):
        book = Rehearsal(self.repo)
        legacy(book.home, self.archive, missing=True)
        with self.assertRaisesRegex(ValueError, "lost"):
            book.prepare(self.repo, archive=self.archive)
        self.assertFalse(book.new.exists())

    def test_explicit_root_cannot_claim_routing(self):
        route = self.home / managed.ROUTING
        put(self.archive / "skills/routing.md", b"original")
        put(route, b"local")
        with self.assertRaisesRegex(ValueError, "routing.md"):
            self.runbook.prepare(self.repo, archive=self.archive)
        self.assertEqual(route.read_bytes(), b"local")
        self.assertFalse(self.runbook.new.exists())

    def test_history_drift_blocks_switch_and_restore(self):
        history = self.archive / "skills/probe/SKILL.md"
        for active in (False, True):
            with self.subTest(active=active):
                book = Rehearsal(self.repo)
                legacy(book.home, self.archive)
                approval = book.prepare(self.repo, archive=self.archive)
                if active:
                    book.switch(approval)
                previous = book.home
                put(history, b"external")
                with self.assertRaisesRegex(ValueError, "历史"):
                    book.restore() if active else book.switch(approval)
                self.assertEqual(book.home, previous)
                self.assertEqual(history.read_bytes(), b"external")

    def test_process_exit_blocks_access_until_restore(self):
        book = self.runbook
        approval = book.prepare(self.repo, archive=self.archive)
        pid = os.fork()
        if pid == 0:
            try:
                book.switch(approval, verify=lambda active: os._exit(73))
            finally:
                os._exit(74)
        self.assertEqual(os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), 73)
        with self.assertRaisesRegex(ValueError, "恢复"):
            managed.read(book.home)
        self.assertFalse((book.current / managed.STATE).exists())
        book.restore()
        self.assertEqual(book.home, self.home)
        book.switch(approval)
        book.restore()

    def test_selector_edit_during_acceptance_is_preserved(self):
        book = self.runbook
        approval = book.prepare(self.repo, archive=self.archive)

        def edit(active):
            other = book.root / "external"
            other.symlink_to(active.name)
            other.replace(book.current)

        with self.assertRaisesRegex(ValueError, "选择器外改"):
            book.switch(approval, verify=edit)
        self.assertEqual(os.readlink(book.current), book.new.name)
        self.assertNotIn("accepted", (book.root / "events").read_text())
