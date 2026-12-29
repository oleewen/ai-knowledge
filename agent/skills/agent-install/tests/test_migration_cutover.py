"""Exercise the public cutover CLI with a simulated installer in a disposable HOME."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from migration_plan_history import HISTORY

OLD = "rules/coding/java-guidelines.md"
NEW = HISTORY[OLD][0]


class CutoverTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.target = self.home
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

    def invoke(self, *args, child=":", success=True, workspace=None, raw=(), default=False, scope="a"):
        cmd = [sys.executable, "-B", SCRIPTS / "migration_cutover.py",
               "--store", self.store, "--home", self.home, "--agent-root", self.agent,
               "--target", self.target, "--agents", "codex", "--scope", scope, *args,
               "--", "/opt/homebrew/bin/bash", "-ec", 'echo "child=$AM_MIGRATION_CHILD"; source /dev/stdin',
               "installer", *raw]
        if workspace is not False:
            cmd.extend(["--workspace", str(workspace or self.home / "new")])
        res = subprocess.run(cmd, cwd=self.home, input=child, capture_output=True, text=True,
                             env=dict(os.environ, HOME=str(self.home), AM_DEFAULT_PLAN=str(int(default))))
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

    def test_offline_cutover_never_runs_child_on_current_environment(self):
        self.put(self.agent / NEW, b"runtime")
        for name in ("manifest.lock", ".agent-install/environment.json"):
            with self.subTest(name=name):
                path = self.put(self.store / name, b'{"schema": 2}')
                stamp = path.stat().st_mtime_ns
                output = self.invoke(child="touch started", success=False)
                self.assertIn("历史", output)
                self.assertFalse((self.home / "started").exists())
                self.assertEqual((path.stat().st_mtime_ns, path.read_bytes()), (stamp, b'{"schema": 2}'))
                path.unlink()

    def test_package_preview_only_advertises_distributed_files(self):
        self.put(self.agent / NEW, b"unselected")
        src = self.agent / "skills/demo"
        self.put(src / "manifest.yaml", b"distribution: {include: [manifest.yaml, SKILL.md, references, tests]}")
        for name in ("SKILL.md", "references/README.md", "tests/demo", "other"):
            self.put(src / name, b"demo")
        packages = [dict(source=str(src), store_path="skills/demo", name="demo", kind="skill",
                         version="1", manifest_digest="abc", artifact_digest="def")]
        output = self.invoke("--dry-run", "--plan-json", json.dumps({"packages": packages, "requested": ["demo"]}))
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

    def test_projected_consumer_replaced_before_cleanup(self):
        self.legacy()
        rel = "modules/example/entry.sh"
        self.put(self.store / rel, f"~/.agents/{OLD}".encode())
        self.put(self.agent / rel, b"new entry")
        plan = json.loads(self.invoke("--dry-run").splitlines()[0])
        self.assertIn(OLD, plan["delete"])
        self.invoke("--approve-migration", self.approval(), child=self.install)
        self.assertFalse(self.old.exists())

    def test_projected_new_consumer_keeps_legacy_entry(self):
        link = self.legacy()
        self.put(self.agent / "skills/demo/SKILL.md", f"../../{OLD}".encode())
        plan = json.loads(self.invoke("--dry-run").splitlines()[0])
        self.assertNotIn(OLD, plan["delete"])
        self.invoke("--approve-migration", self.approval(),
                    child=self.install + "; cp -R repo/agent/skills .agents/")
        self.assertTrue(self.old.exists() and link.exists())

    def test_pinned_legacy_sibling_keeps_link_without_blocking_verified_leaf(self):
        rel = "layouts/documents/markdown.md"
        new = "modules/core/writing/contracts/documents/markdown.md"
        data = (SCRIPTS.parents[2] / new).read_bytes()
        self.put(self.agent / new, data)
        old = self.put(self.store / rel, data)
        pinned = self.put(old.with_name("session-path.md"), b"historical")
        link = self.home / ".cursor/layouts"
        link.parent.mkdir()
        link.symlink_to(self.store / "layouts")
        sys.path.insert(0, str(SCRIPTS))
        self.addCleanup(sys.path.pop, 0)
        import migration_plan
        from unittest.mock import patch
        key = migration_plan._owner(self.agent / "layouts")
        self.put(self.store / f".agent-install/manifests/layouts/{key}.manifest",
                 b"# agent-install manifest v1\ndocuments\n")
        self.assertNotIn(rel, json.loads(self.invoke("--dry-run").splitlines()[0])["delete"])
        import migration_ides
        with patch.dict(migration_plan.PRESERVED, {
            "layouts/documents/session-path.md": hashlib.sha256(pinned.read_bytes()).hexdigest()
        }), patch.dict(migration_plan.HISTORY, {rel: (new, hashlib.sha256(data).hexdigest())}):
            self.put(self.store / new, data)
            plan = migration_plan.build_plan(self.store, self.agent, home=self.home)
            result = migration_ides.preview(plan, self.store, self.home)
            self.assertIn(str(link), result["retained"])
            self.assertFalse(result["migrated"])
            migration_ides.apply(result)
            self.assertTrue(link.is_symlink() and (link.parent / new).is_file())

    def test_archive_reuse_and_conflict(self):
        sys.path.insert(0, str(SCRIPTS))
        self.addCleanup(sys.path.pop, 0)
        import migration_archive as archive
        data = b"approved archive"
        info = dict(path=".agent-install/archives/test.zip", sha256=archive.sha(data))
        path = self.store / info["path"]
        archive.verify(self.store, info, data)
        archive.verify(self.store, info)
        path.write_bytes(b"foreign")
        with self.assertRaises(RuntimeError):
            archive.verify(self.store, info, data)
        self.assertEqual(path.read_bytes(), b"foreign")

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

    def test_retry_after_second_backup_conflict_reuses_verified_backups(self):
        link = self.legacy()
        second = self.old.with_name("maven-guidelines.md")
        source = (SCRIPTS.parents[2] / NEW).with_name(second.name)
        self.put(second, source.read_bytes())
        self.put((self.agent / NEW).with_name(second.name), source.read_bytes())
        backups = self.store / ".agent-install/backups"

        def backup(path):
            return backups / hashlib.sha256(path.read_bytes()).hexdigest() / path.relative_to(self.store)

        first, conflict = backup(self.old), backup(second)
        original = self.doc.read_bytes()
        self.put(conflict, b"foreign")
        self.invoke("--approve-migration", self.approval(), child=self.install, success=False)
        self.assertEqual(b"foreign", conflict.read_bytes())
        self.assertEqual(self.old.read_bytes(), first.read_bytes())
        self.assertEqual(source.read_bytes(), second.read_bytes())
        self.assertTrue(link.is_symlink())
        self.assertEqual(original, self.doc.read_bytes())
        saved = first.stat().st_mtime_ns
        conflict.rename(self.home / "preserved")
        self.invoke("--approve-migration", self.approval(), child=self.install)
        self.assertFalse(self.old.exists())
        self.assertFalse(second.exists())
        self.assertEqual(saved, first.stat().st_mtime_ns)
        self.assertEqual(source.read_bytes(), conflict.read_bytes())
        self.assertEqual([original], [p.read_bytes() for p in self.doc.parent.glob("AGENTS.md.bak.*")])

    def test_retry_skips_unsafe_instruction_backup_and_saves_new_document(self):
        self.legacy()
        original = self.doc.read_bytes()
        base = self.doc.with_name("AGENTS.md.bak." + hashlib.sha256(original).hexdigest()[:16])
        base.symlink_to(self.doc)
        blocked = self.put(self.store / ".agent-install/backups", b"foreign")
        self.invoke("--approve-migration", self.approval(), child=self.install, success=False)
        blocked.rename(self.home / "preserved")
        other = self.put(self.home / "CLAUDE.md", original)
        self.invoke("--approve-migration", self.approval(), child=self.install)
        self.assertTrue(base.is_symlink())
        self.assertEqual([original], [p.read_bytes() for p in self.doc.parent.glob("AGENTS.md.bak.*")
                                      if not p.is_symlink()])
        self.assertEqual([original], [p.read_bytes() for p in self.home.glob("CLAUDE.md.bak.*")])
        self.assertIn(NEW, other.read_text())

    def test_unsafe_matching_backups_cannot_authorize_cleanup(self):
        self.legacy()
        original = self.old.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        backup = self.store / ".agent-install/backups" / digest / OLD
        backup.parent.mkdir(parents=True)
        for kind in ("symlink", "hardlink", "mode"):
            with self.subTest(kind=kind):
                if kind == "symlink":
                    backup.symlink_to(self.old)
                elif kind == "hardlink":
                    backup.hardlink_to(self.old)
                else:
                    self.put(backup, original)
                    backup.chmod(self.old.stat().st_mode ^ 0o100)
                output = self.invoke("--approve-migration", self.approval(),
                                     child=self.install, success=False)
                self.assertIn(str(backup), output)
                self.assertEqual(original, self.old.read_bytes())
                backup.rename(self.home / kind)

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
        self.put(self.agent / "modules/core/manifest.yaml", b"name: core")
        package = dict(name="core", source=str(self.agent / "modules/core"), kind="module",
                       store_path="modules/core", target="modules/core", version="1",
                       manifest_digest="abc", artifact_digest="def")
        self.put(self.store / "configs", b"WORK_SPACE=old")
        self.doc.parent.mkdir()
        self.invoke("--plan-json", json.dumps({"packages": [package], "requested": ["core"]}), child=self.install + """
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

    def test_project_consumers_keep_old_leaf_after_global_switch(self):
        self.legacy()
        self.target = self.home / "project"
        link = self.target / ".cursor/rules/java.md"
        link.parent.mkdir(parents=True)
        link.symlink_to(self.old)
        docs = [self.target / name for name in ("AGENTS.md", "CLAUDE.md", ".claude/CLAUDE.md")]
        content = f"~/.agents/{OLD}".encode()
        for path in docs:
            self.put(path, content)
        original = self.old.read_bytes()
        preview = json.loads(self.invoke("--dry-run").splitlines()[0])
        self.invoke("--approve-migration", self.approval(), child=self.install)
        self.assertTrue(link.exists())
        self.assertEqual(original, link.read_bytes())
        self.assertIn(NEW, self.doc.read_text())
        for path in [link, *docs]:
            self.assertIn(str(path), preview["consumers"][OLD])
        for path in docs:
            self.assertEqual(content, path.read_bytes())

    def test_project_consumer_added_during_install_stops_cleanup(self):
        link = self.legacy()
        self.target = self.home / "project"
        self.target.mkdir()
        self.invoke("--approve-migration", self.approval(), success=False,
                    child=self.install + f"; echo '~/.agents/{OLD}' > project/AGENTS.md")
        self.assertTrue(link.is_symlink())
        self.assertTrue(self.old.exists())
        self.assertFalse(self.new.exists())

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
        self.put(src / "manifest.yaml", b"name: other")
        package = dict(name="other", source=str(src), store_path="modules/other", kind="module",
                       version="1", manifest_digest="abc", artifact_digest="def")
        out = self.invoke("--dry-run", "--plan-json", json.dumps({"packages": [package], "requested": ["other"]}))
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

    def test_workspace_from_project_config_with_missing_global_config(self):
        config = self.put(self.home / ".docsconfig",
                          f"REPO_DIR={self.home.name}\nDOC_DIR=docs\nAGENT_ROOT=~\nAGENT_DIR=data\n".encode())
        before = config.read_bytes()
        self.put(self.home / "data/configs", b'WORK_SPACE="~/new/"\n')
        self.invoke(workspace=False, child="mkdir .agents; echo 'WORK_SPACE=~/new' > .agents/configs")
        self.assertEqual(before, config.read_bytes())
        self.assertEqual(b"WORK_SPACE=~/new\n", (self.store / "configs").read_bytes())

    def test_excluded_top_level_directory_is_not_a_planned_package(self):
        self.put(self.agent / "skills/tests/run.sh", b"dev")
        self.put(self.store / "skills/tests/run.sh", b"dev")
        self.assertNotIn("skills/tests/run.sh", self.invoke("--dry-run"))
        self.invoke(child="rm .agents/skills/tests/run.sh")
        self.assertFalse((self.store / "skills/tests/run.sh").exists())

    def test_pruned_development_links_restore_on_failure_and_allow_success(self):
        links = []
        for rel in ("tests/run.sh", ".hypothesis/file", "test-core.sh"):
            self.put(self.agent / "skills" / rel, b"dev")
            self.put(self.store / "skills" / rel, b"dev")
            link = self.home / ".codex/skills" / Path(rel).parts[0]
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(self.store / "skills" / link.name)
            links.append(link)
        child = "rm .codex/skills/{tests,.hypothesis,test-core.sh}"
        self.invoke(success=False, child=child + "; exit 3")
        self.assertTrue(all(p.is_symlink() for p in links))
        self.invoke(child=child)
        self.assertFalse(any(p.is_symlink() for p in links))

    def test_default_plan_only_adds_unpacked_contracts_and_routing(self):
        files = ["skills/routing.md", "modules/knowledge/instance/contracts/profile.md",
                 "modules/knowledge/authoring/contracts/write-as-fact.md",
                 "modules/core/collaboration/contracts/gates.md",
                 "modules/core/development/contracts/skills/tree.md",
                 "modules/core/development/contracts/skills/example.yaml"]
        excluded = ["modules/core/development/src/compat.py", "modules/other/contracts/local.md",
                    "modules/core/development/contracts/tests/example.md"]
        for name in files + excluded:
            self.put(self.agent / name, b"payload")
        plan = ["--plan-json", '{"packages": [], "requested": []}']
        for scope, default, expected in (("a", True, files), ("s", True, files[:1]),
                                         ("m", True, []), ("a", False, [])):
            out = self.invoke("--dry-run", *plan, scope=scope, default=default)
            for name in files + excluded:
                self.assertEqual(name in expected, name in out, name)
        self.put(self.store / files[2], b"existing")
        self.invoke(*plan, default=True, child="cp -R repo/agent/{skills,modules} .agents/; exit 3",
                    success=False)
        self.assertEqual(b"existing", (self.store / files[2]).read_bytes())
        self.assertFalse((self.store / files[0]).exists())
        self.assertTrue((self.store / excluded[0]).exists())

    def test_cp_fallback_materializes_sibling_skill_link_and_restores_on_failure(self):
        for root in self.agent, self.store:
            self.put(root / "skills/demo/SKILL.md", b"selected")
            (root / "skills/linked").symlink_to("demo")
        path = self.store / "skills/linked"
        child = "rm .agents/skills/linked; cp -R repo/agent/skills/demo .agents/skills/linked"
        self.invoke(child=child + "; exit 3", success=False)
        self.assertTrue(path.is_symlink())
        self.invoke(child=child)
        self.assertFalse(path.is_symlink())
        self.assertEqual(b"selected", (path / "SKILL.md").read_bytes())
