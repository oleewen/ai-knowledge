"""Public migration preview contracts, isolated from the user's installation."""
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
import migration_plan as migration


class MigrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.store = self.home / ".agents"
        self.agent = self.home / "repo/agent"

    def put(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def plan(self, **kwargs):
        return migration.build_plan(self.store, self.agent, home=self.home, **kwargs)

    def test_unknown_and_escaping_link_are_preserved_without_following(self):
        old = self.put(self.store / "rules/private", b"abc")
        link = old.with_name("outside")
        link.symlink_to(self.home)
        plan = self.plan()
        self.assertEqual([], plan["delete"])
        self.assertEqual({"rules/private", "rules/outside"}, set(plan["keep"]))
        self.assertEqual(str(self.home), plan["snapshots"][str(link)]["link_target"])
        snap = plan["snapshots"][str(old)]
        self.assertEqual(old.stat().st_mtime_ns, snap["mtime_ns"])
        self.assertEqual("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
                         snap["sha256"])

    def claim(self, category, entry, owner=None):
        if owner is None:
            key = 2166136261
            for byte in os.fsencode(self.agent / category):
                key = ((key ^ byte) * 16777619) & 0xffffffff
            owner = f"{key:08x}"
        return self.put(self.store / ".agent-install/manifests" / category / (owner + ".manifest"),
                        f"# agent-install manifest v1\n{entry}\n".encode())

    def test_inventory_is_pinned_to_pre_cutover_git_tree(self):
        git_paths = subprocess.check_output(
            ["git", "ls-tree", "-r", "--name-only", "c548dc7f", "agent"],
            cwd=SCRIPTS.parents[3], text=True).splitlines()
        from migration_plan_history import GIT_TARGETS
        self.assertFalse({target for target, *_ in GIT_TARGETS.values()} - set(git_paths))
        payload = json.dumps(migration.HISTORY, sort_keys=True).encode()
        self.assertEqual(hashlib.sha256(payload).hexdigest(),
                         "281c9ba64c50ad3cdb9d4e4f4d6494dac3bd6d496c6c7bb11494af246f645650")

    def test_legacy_routing_contracts_have_current_destinations(self):
        for name, target in (("skills.md", "skills/routing.md"),
                             ("gates.md", "modules/core/collaboration/contracts/gates.md")):
            old = "protocols/routing/" + name
            self.assertEqual(migration.HISTORY[old][0], target)
            self.assertTrue((SCRIPTS.parents[2] / target).is_file())
            self.claim("protocols", "routing")
            self.put(self.store / old, b"custom routing")
            self.assertEqual(self.plan()["keep"][old], "modified")

    def managed(self):
        old = "rules/coding/java-guidelines.md"
        new = migration.HISTORY[old][0]
        data = (SCRIPTS.parents[2] / new).read_bytes()
        self.put(self.store / old, data)
        self.put(self.agent / new, data)
        self.put(self.store / new, data)
        return old, new

    def test_require_unique_source_exact_history_and_reachable_replacement(self):
        old, new = self.managed()
        self.assertIn(old, self.plan()["keep"])
        self.claim("rules", "coding")
        private = "rules/coding/private.md"
        self.put(self.store / private, (self.store / old).read_bytes())
        plan = self.plan()
        self.assertEqual([old], plan["delete"])
        self.assertEqual(new, plan["migrate"][old])
        self.assertIn(private, plan["keep"])
        self.put(self.store / new, b"other")
        self.assertIn(old, self.plan()["keep"])
        self.put(self.store / new, (self.agent / new).read_bytes())
        self.claim("rules", "coding", "other")
        self.assertEqual("ownership-conflict", self.plan()["keep"][old])

    def test_all_link_and_instruction_consumers_must_switch_first(self):
        old, new = self.managed()
        self.claim("rules", "coding")
        links = []
        for ide in ("codex", "claude", "cursor", "trae", "workbuddy", "kiro"):
            link = self.home / ("." + ide) / "rules/coding"
            link.parent.mkdir(parents=True)
            link.symlink_to("../../.agents/rules/coding")
            links.append(link)
        config = self.put(self.home / ".codex/AGENTS.md",
                          f"~/.agents/{old} ~/.agents/scripts/unknown.sh".encode())
        plan = self.plan()
        self.assertEqual(6, len(plan["ides"]))
        self.assertEqual(7, len(plan["consumers"][old]))
        self.assertIn("scripts/unknown.sh", plan["consumers"])
        self.assertEqual("pending-consumer", self.plan(migrated=links)["keep"][old])
        self.assertEqual([old], self.plan(migrated=links + [config])["delete"])
        self.put(self.store / old, b"custom")
        self.assertEqual("modified", self.plan(migrated=links + [config])["keep"][old])

    def test_cli_previews_only_explicit_changes_and_writes_nothing(self):
        old, new = self.managed()
        self.claim("rules", "coding")
        self.put(self.store / new, b"prior")
        extra = "modules/core/example"
        source = self.put(self.agent / extra, b"extra")
        config = self.put(self.home / ".claude/CLAUDE.md", b"custom\r\n")
        link = config.with_name("layouts")
        link.symlink_to(self.store / "layouts")

        def inventory():
            return {p: (p.lstat().st_mtime_ns, os.readlink(p) if p.is_symlink()
                        else p.read_bytes() if p.is_file() else None)
                    for p in self.home.rglob("*")}

        before = inventory()
        command = [sys.executable, "-B", str(SCRIPTS / "migration_plan.py"), "--dry-run",
                   "--home", str(self.home), "--store", str(self.store),
                   "--agent-root", str(self.agent), "--planned",
                   json.dumps({new: str(self.agent / new), extra: str(source)})]
        plan = json.loads(subprocess.check_output(command, env=dict(os.environ, HOME=str(self.home))))
        self.assertEqual([extra], plan["add"])
        self.assertEqual([new], plan["overwrite"])
        self.assertEqual([old], plan["delete"])
        self.assertEqual({old, new}, set(plan["backup"]))
        self.assertEqual(before, inventory())
        with self.assertRaises(ValueError):
            self.plan(planned={"../escape": source})

    def test_materialized_scripts_require_install_evidence_beyond_same_hash(self):
        old = "scripts/tools/validate-knowledge.sh"
        target = migration.HISTORY[old][0]
        wrapper = b"""#!/usr/bin/env bash
set -eu
home="$(cd "$(dirname "$0")/../../" && pwd)"
exec "$BASH" "$home/modules/knowledge/instance/cli/scripts/validate-knowledge.sh" "$@"
"""
        self.put(self.store / old, wrapper)
        self.put(self.agent / target, b"module")
        self.put(self.store / target, b"module")
        self.assertIn(old, self.plan()["keep"])
        self.claim("modules", "knowledge")
        self.assertIn(old, self.plan()["keep"])
        anchor = "scripts/docs-core.sh"
        source = "modules/core/foundation/scripts/lib/docs-core.sh"
        data = Path(__file__).with_name("docs-core-405fbd14.txt").read_bytes()
        self.put(self.store / anchor, data)
        current = (SCRIPTS.parents[2] / source).read_bytes()
        self.put(self.agent / source, current)
        self.claim("modules", "core\nknowledge")
        self.assertEqual("unreachable-target", self.plan()["keep"][anchor])
        self.put(self.store / source, current)
        self.assertEqual(source, self.plan()["replacements"][anchor])
        self.assertEqual({old, anchor}, set(self.plan()["delete"]))
        self.claim("scripts", "tools", "foreign")
        self.assertIn(old, self.plan()["keep"])

    def test_third_party_skill_and_legacy_alias_block_cleanup(self):
        old, new = self.managed()
        self.claim("rules", "coding")
        skill = self.put(self.store / "skills/custom/SKILL.md", f"~/.agents/{old}".encode())
        alias = self.store / "rules/alias"
        alias.symlink_to("coding/java-guidelines.md")
        plan = self.plan()
        self.assertEqual("pending-consumer", plan["keep"][old])
        self.assertEqual({str(skill), str(alias)}, set(plan["consumers"][old]))
        self.assertEqual(new, plan["replacements"][old])

    def test_relative_skill_links_protect_only_store_resources(self):
        old, _ = self.managed()
        self.claim("rules", "coding")
        skill = self.put(self.store / "skills/local/SKILL.md",
                         b"[rules](../../rules/CONVENTIONS.md) "
                         b"[java](../../rules/coding/java-guidelines.md#style) "
                         b"[private](scripts/lib/path.sh)")
        private = self.put(self.store / "skills/local/references/usage.md",
                           b"[helper](../scripts/lib/path.sh)")
        self.put(self.store / "skills/local/scripts/lib/path.sh", b"local")
        plan = self.plan()
        self.assertNotIn(old, plan["delete"])
        self.assertEqual("pending-consumer", plan["keep"][old])
        self.assertEqual([str(skill)], plan["consumers"]["rules/CONVENTIONS.md"])
        self.assertEqual([str(skill)], plan["consumers"][old])
        self.assertNotIn("scripts/lib/path.sh", plan["consumers"])
        self.assertIn(str(skill), plan["snapshots"])
        self.assertNotIn(str(private), plan["snapshots"])
        self.assertEqual([old], self.plan(migrated=[skill])["delete"])

    def test_renamed_python_entry_and_foundation_copy(self):
        self.claim("scripts", "lib\ntools")
        old = "scripts/tools/function_labels.py"
        new = migration.HISTORY[old][0]
        self.put(self.store / old, f"""#!/usr/bin/env python3
import os, sys
from pathlib import Path
home = Path(__file__).resolve().parents[2]
os.environ["PYTHONPATH"] = str(home)
os.execv(sys.executable, [sys.executable, "-B", str(home / "{new}"), *sys.argv[1:]])
""".encode())
        other = "scripts/lib/path.sh"
        dest = "modules/core/foundation/" + other
        self.put(self.store / other, (SCRIPTS.parents[2] / dest).read_bytes())
        for target in (new, dest):
            self.put(self.agent / target, b"runtime")
            self.put(self.store / target, b"runtime")
        self.assertEqual({old: new, other: dest}, self.plan()["migrate"])
