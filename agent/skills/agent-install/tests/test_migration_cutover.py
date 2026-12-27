"""Exercise the public cutover CLI with a simulated installer in a disposable HOME."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
OLD = "rules/coding/java-guidelines.md"
NEW = "modules/core/engineering/contracts/coding/java-guidelines.md"


class CutoverTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.agent = self.home / "repo/agent"
        self.store = self.home / ".agents"
        self.lock = self.store / "manifest.lock"
        self.old = self.store / OLD
        self.new = self.store / NEW
        self.doc = self.home / ".codex/AGENTS.md"

    def put(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def invoke(self, *args, child=":", success=True, workspace=None, raw=()):
        cmd = [sys.executable, "-B", SCRIPTS / "migration_cutover.py",
               "--store", self.store, "--home", self.home, "--agent-root", self.agent,
               "--target", self.home, "--agents", "codex", "--scope", "a", *args,
               "--", "/opt/homebrew/bin/bash", "-ec", 'echo "child=$AM_MIGRATION_CHILD"; source /dev/stdin',
               "installer", "--workspace", str(workspace or self.home / "new"), *raw]
        res = subprocess.run(cmd, cwd=self.home, input=child, capture_output=True, text=True,
                             env=dict(os.environ, HOME=str(self.home)))
        self.assertEqual(success, res.returncode == 0, res.stderr)
        return res.stdout + res.stderr

    def test_preview_runs_child_and_fresh_install_needs_no_approval(self):
        self.put(self.agent / NEW, b"runtime")
        output = self.invoke("--dry-run")
        self.assertIn("child=1", output)
        self.assertIn(NEW, output)
        self.assertFalse(self.store.exists())
        self.invoke(child='mkdir .agents; echo \"WORK_SPACE=~/new\" > .agents/configs')
        self.assertTrue((self.store / "configs").exists())

    def test_package_preview_only_advertises_distributed_files(self):
        self.put(self.agent / NEW, b"unselected")
        src = self.agent / "skills/demo"
        self.put(src / "manifest.yaml", b"distribution: {include: [SKILL.md, references, tests]}")
        for name in ("SKILL.md", "references/README.md", "tests/demo", "other"):
            self.put(src / name, b"demo")
        packages = [{"source": str(src), "store_path": "skills/demo", "name": "demo"}]
        output = self.invoke("--dry-run", "--plan-json", json.dumps({"packages": packages}))
        self.assertIn("skills/demo/SKILL.md", output)
        self.assertIn("skills/demo/references/README.md", output)
        for name in (NEW, "skills/demo/tests", "skills/demo/other"):
            self.assertNotIn(name, output)

    def legacy(self):
        data = (SCRIPTS.parents[2] / NEW).read_bytes()
        self.put(self.old, data)
        self.put(self.agent / NEW, data)
        key = 2166136261
        for byte in os.fsencode(self.agent / "rules"):
            key = ((key ^ byte) * 16777619) & 0xffffffff
        self.put(self.store / f".agent-install/manifests/rules/{key:08x}.manifest",
                 b"# agent-install manifest v1\ncoding\n")
        self.put(self.doc, f"~/.agents/{OLD}\n~/.agents/rules/unknown\n".encode())
        link = self.home / ".cursor/rules"
        link.parent.mkdir()
        link.symlink_to(self.store / "rules")
        return link

    def approval(self):
        output = self.invoke("--dry-run")
        return next(line.split()[-1] for line in output.splitlines()
                    if line.startswith("migration-approval: "))

    def test_approval_required_and_invalidated_by_lock_or_reference_change(self):
        self.legacy()
        token = self.approval()
        self.assertNotIn("child=", self.invoke(success=False))
        self.put(self.lock, b"other")
        self.assertNotIn("child=", self.invoke("--approve-migration", token, success=False))
        token = self.approval()
        self.put(self.doc, b"changed")
        self.assertNotIn("child=", self.invoke("--approve-migration", token, success=False))
        self.assertTrue(self.old.exists())

    install = 'cp -R repo/agent/modules .agents/'

    def test_approved_switch_then_idempotent_reinstall(self):
        link = self.legacy()
        before = self.doc.read_bytes()
        token = self.approval()
        self.assertTrue(link.is_symlink())
        self.assertEqual(before, self.doc.read_bytes())
        self.invoke("--approve-migration", token, child=self.install)
        self.assertFalse(link.is_symlink())
        self.assertTrue((link.parent / "modules").samefile(self.store / "modules"))
        self.assertEqual(before.replace(OLD.encode(), NEW.encode()), self.doc.read_bytes())
        self.assertFalse(self.old.exists())
        saved = list(self.store.rglob(self.old.name))
        self.assertEqual(2, len(saved))
        self.assertTrue(all(p.read_bytes() == self.new.read_bytes() for p in saved))
        self.invoke(child=self.install)
        self.assertEqual([before], [p.read_bytes() for p in self.doc.parent.glob("AGENTS.md.bak.*")])
        self.assertEqual(saved, list(self.store.rglob(self.old.name)))

    def test_ordinary_failure_restores_batch_and_lock_without_reverting_external_edits(self):
        self.put(self.agent / NEW, b"new")
        self.put(self.new, b"before")
        self.put(self.lock, b"packages: []")
        package = dict(name="core", source=str(self.agent / "modules/core"), kind="module",
                       store_path="modules/core", target="modules/core", version="1",
                       manifest_digest="abc", artifact_digest="def")
        self.put(self.store / "configs", b"WORK_SPACE=old")
        self.doc.parent.mkdir()
        self.invoke("--plan-json", json.dumps({"packages": [package]}), child=self.install + """
cat > .agents/manifest.lock <<'EOF'
packages:
  - kind: module
    name: core
    version: "1"
    digest: "def"
    manifest_digest: "abc"
EOF
echo 'WORK_SPACE=~/new' > .agents/configs
ln -s "$HOME/.agents/modules" .codex/modules
echo local > .codex/private
echo local > .agents/modules/private
exit 3""", success=False)
        self.assertEqual(b"before", self.new.read_bytes())
        self.assertEqual(b"packages: []", self.lock.read_bytes())
        self.assertEqual(b"WORK_SPACE=old", (self.store / "configs").read_bytes())
        self.assertFalse((self.doc.parent / "modules").is_symlink())
        for root in (self.doc.parent, self.store / "modules"):
            self.assertEqual(b"local\n", (root / "private").read_bytes())

    def test_lock_drift_during_successful_child_stops_activation(self):
        link = self.legacy()
        self.put(self.lock, b"original")
        token = self.approval()
        self.invoke("--approve-migration", token, success=False,
                    child=self.install + "; echo external > .agents/manifest.lock")
        self.assertEqual(b"external\n", self.lock.read_bytes())
        self.assertTrue(link.is_symlink())
        self.assertTrue(self.old.exists())
        self.assertFalse(self.new.exists())
        self.assertFalse(list(self.doc.parent.glob("*.bak.*")))

    def test_unknown_metadata_survives_failed_child(self):
        self.put(self.lock, b"locked")
        self.put(self.agent / NEW, b"new")
        self.put(self.new, b"before")
        self.put(self.store / "configs", b"WORK_SPACE=old")
        output = self.invoke(success=False, child=self.install + """
echo external > .agents/manifest.lock
echo external > .agents/configs
echo external > .agents/platform-discovery.json
exit 3""")
        for path in (self.lock, self.store / "configs", self.store / "platform-discovery.json"):
            self.assertEqual(b"external\n", path.read_bytes())
            self.assertIn(str(path), output)
        self.assertEqual(b"before", self.new.read_bytes())

    def test_new_reference_stops_before_ide_or_instruction_switch(self):
        link = self.legacy()
        token = self.approval()
        self.invoke("--approve-migration", token, success=False,
                    child=self.install + f"; echo '~/.agents/{OLD}' > CLAUDE.md")
        self.assertTrue(self.old.exists())
        self.assertTrue(link.is_symlink())
        self.assertFalse(self.new.exists())
        self.assertFalse(list(self.doc.parent.glob("*.bak.*")))
        self.assertTrue((self.home / "CLAUDE.md").exists())

    def test_unselected_replacement_already_on_disk_does_not_trigger_migration(self):
        link = self.legacy()
        self.put(self.new, self.old.read_bytes())
        src = self.agent / "modules/other"
        self.put(src / "data", b"other")
        package = dict(name="other", source=str(src), store_path="modules/other")
        out = self.invoke("--dry-run", "--plan-json", json.dumps({"packages": [package]}))
        self.assertIn('"delete": []', out)
        self.assertIn('"actions": []', out)
        self.assertIn('"replace": []', out)
        self.assertTrue(link.is_symlink())

    def test_workspace_resolves_home_alias_before_formatting_configs(self):
        alias = self.home / "alias"
        alias.symlink_to(self.home)
        self.invoke(workspace=alias / "workspaces",
                    child="mkdir .agents; echo 'WORK_SPACE=~/workspaces' > .agents/configs")
        self.assertEqual("WORK_SPACE=~/workspaces\n", (self.store / "configs").read_text())

    def test_approval_binds_workspace(self):
        self.legacy()
        token = self.approval()
        output = self.invoke("--approve-migration", token, workspace=self.home / "other",
                             child=self.install, success=False)
        self.assertNotIn("child=", output)

    def test_cleanup_failure_restores_instructions_links_and_installation(self):
        link = self.legacy()
        doc = self.doc.read_bytes()
        token = self.approval()
        self.invoke("--approve-migration", token, success=False,
                    child=self.install + "; echo user > .agents/.agent-install/backups")
        self.assertEqual(doc, self.doc.read_bytes())
        self.assertTrue(link.is_symlink())
        self.assertFalse((link.parent / "modules").is_symlink())
        self.assertFalse(self.new.exists())
        self.assertTrue(self.old.exists())
        self.assertEqual("user\n", (self.store / ".agent-install/backups").read_text())

    def test_ambiguous_reference_to_same_leaf_blocks_cleanup(self):
        self.legacy()
        self.put(self.doc, self.doc.read_bytes() + OLD.encode())
        self.invoke("--approve-migration", self.approval(), child=self.install)
        self.assertTrue(self.old.exists())
        self.assertIn(NEW, self.doc.read_text())
        self.assertIn(OLD, self.doc.read_text())

    def test_from_only_uses_external_source_and_rolls_back_its_files(self):
        link = self.legacy()
        src = self.home / "vendor/demo"
        self.put(src / "SKILL.md", b"selected")
        raw = ["--from", str(src)]
        output = self.invoke("--dry-run", raw=raw)
        self.assertIn("skills/demo/SKILL.md", output)
        self.assertIn('"delete": []', output)
        self.assertIn('"actions": []', output)
        child = "mkdir -p .agents/skills; cp -R vendor/demo .agents/skills/; exit 4"
        self.assertIn("child=1", self.invoke(raw=raw, child=child, success=False))
        self.assertFalse((self.store / "skills/demo/SKILL.md").exists())
        self.assertTrue(link.is_symlink())
