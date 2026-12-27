"""Replay a legacy six-IDE installation through the public shell entry point."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
INSTALL = ROOT / "agent/skills/agent-install/scripts/agent-install.sh"
IDES = ("codex", "cursor", "claude", "kiro", "trae", "workbuddy")
OLD = "rules/coding/java-guidelines.md"
NEW = "modules/core/engineering/contracts/coding/java-guidelines.md"


def snapshot(root):
    result = {}
    for path in root.rglob("*"):
        info = path.lstat()
        data = None
        if path.is_symlink():
            data = os.readlink(path)
        elif path.is_file():
            data = hashlib.sha256(path.read_bytes()).hexdigest()
        result[str(path.relative_to(root))] = (info.st_mode, info.st_mtime_ns, data)
    return result


class AgentModulesCutover(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.store = self.home / ".agents"
        self.workspace = self.home / "ws"
        self.workspace.mkdir()
        self.env = {
            "HOME": str(self.home),
            "PATH": os.pathsep.join(("/opt/homebrew/bin", os.environ["PATH"])),
            "AGENT_INSTALL_PYTHON": sys.executable,
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        self.old = self.store / OLD
        self.old.parent.mkdir(parents=True)
        self.java = (ROOT / "agent" / NEW).read_bytes()
        self.old.write_bytes(self.java)
        # The v1 manifest is keyed by FNV-1a of the historical source directory.
        key = 2166136261
        for byte in os.fsencode(ROOT / "agent/rules"):
            key = ((key ^ byte) * 16777619) & 0xffffffff
        manifest = self.store / f".agent-install/manifests/rules/{key:08x}.manifest"
        manifest.parent.mkdir(parents=True)
        manifest.write_bytes(b"# agent-install manifest v1\ncoding\n")
        self.roots = [self.home / f".{ide}" for ide in IDES]
        self.docs = {}
        for root in self.roots:
            root.mkdir()
            (root / "rules").symlink_to(self.store / "rules")
            doc = root / ("CLAUDE.md" if root.name == ".claude" else "AGENTS.md")
            self.docs[doc] = f"# {root.name}\r\n~/.agents/{OLD}\r\n".encode()
            doc.write_bytes(self.docs[doc])
            doc.chmod(0o640)

    def install(self, *args, error=None):
        result = subprocess.run(
            [shutil.which("bash", path=self.env["PATH"]), INSTALL,
             "--workspace", self.workspace, "--meta", ROOT, "--agents=codex",
             "--scope=m", "--packages", "core/engineering/contracts", *args],
            cwd=self.home, env=self.env, capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(result.returncode == 0, error is None, result.stderr + result.stdout[-1500:])
        if error:
            self.assertIn(error, result.stderr)
        return result.stdout

    def preview(self):
        before = snapshot(self.home)
        lines = self.install("--dry-run").splitlines()
        self.assertEqual(before, snapshot(self.home))
        tokens = [line.split()[-1] for line in lines if line.startswith("migration-approval: ")]
        self.assertEqual(len(tokens), 1)
        plan, links, docs = [json.loads(line) for line in lines if line.startswith("{")]
        return tokens[0], plan, links, docs

    def test_approval_is_bound_to_unselected_ide_instructions(self):
        token, plan, _, _ = self.preview()
        self.assertEqual(plan["delete"], [OLD])
        before = snapshot(self.home)
        self.install(error="migration approval missing or changed")
        self.assertEqual(before, snapshot(self.home))

        doc = self.home / ".claude/CLAUDE.md"
        doc.write_bytes(self.docs[doc] + b"external edit\n")
        edited = snapshot(self.home)
        self.install("--approve-migration", token, error="migration approval missing or changed")
        self.assertEqual(edited, snapshot(self.home))

    def test_upgrade_and_reinstall(self):
        token, plan, links, docs = self.preview()
        self.assertEqual(plan["delete"], [OLD])
        self.assertEqual(plan["backup"], [OLD])
        self.assertIn(NEW, plan["add"])
        self.assertCountEqual(
            [(a["op"], a["path"]) for a in links["actions"]],
            [(op, str(root / name)) for root in self.roots
             for op, name in (("remove", "rules"), ("create", "modules"))],
        )
        self.assertCountEqual(
            [(r["path"], r["old"], r["new"]) for r in docs["replace"]],
            [(str(doc), OLD, NEW) for doc in self.docs],
        )
        self.install("--approve-migration", token)
        self.check_upgrade(docs)
        metadata = self.check_metadata()
        saved = self.backups()
        _, again, links, repeat = self.preview()
        for key in ("delete", "backup"):
            self.assertEqual(again[key], [])
        self.assertEqual(links["actions"], [])
        self.assertEqual(repeat["replace"], [])
        self.install()
        self.assertEqual(saved, self.backups())
        self.assertEqual(metadata, self.check_metadata())
        self.check_upgrade(docs)

    def check_metadata(self):
        directory = self.store / ".agent-install"
        owners = json.loads((directory / "ownership.json").read_bytes())["packages"]
        state = json.loads((directory / "environment.json").read_bytes())
        self.assertEqual(state["roots"], ["core/engineering/contracts"])
        self.assertEqual([p["name"] for p in owners], [p["name"] for p in state["packages"]])
        for item, owner in zip(state["packages"], owners):
            rel = item["kind"] + "s/" + item["name"]
            self.assertEqual((owner["target"], item["target"], item["store_path"]), (rel, rel, rel))
            for name, expected in item["files"].items():
                self.assertEqual(hashlib.sha256((self.store / rel / name).read_bytes()).hexdigest(), expected)
        return owners, state

    def backups(self):
        return {name: info for name, info in snapshot(self.home).items()
                if ".bak." in name or "/backups/" in name}

    def check_upgrade(self, docs):
        self.assertFalse(os.path.lexists(self.old))
        self.assertEqual((self.store / NEW).read_bytes(), self.java)
        backups = self.store / ".agent-install/backups"
        saved = list(backups.glob(f"*/{OLD}"))
        self.assertEqual(len(saved), 1)
        self.assertFalse(saved[0].is_symlink())
        self.assertEqual(saved[0].read_bytes(), self.java)
        for doc, original in self.docs.items():
            root = doc.parent
            self.assertFalse(os.path.lexists(root / "rules"), root)
            self.assertTrue((root / "modules").is_symlink(), root)
            self.assertTrue((root / NEW).samefile(self.store / NEW))
            if root.name != ".codex":
                self.assertFalse(os.path.lexists(root / "skills"), root)
            self.assertEqual(doc.read_bytes(), original.replace(OLD.encode(), NEW.encode()))
            self.assertEqual(doc.stat().st_mode & 0o777, 0o640)
            backup = Path(docs["backup"][str(doc)])
            self.assertFalse(backup.is_symlink())
            self.assertEqual(backup.read_bytes(), original)
        self.assertEqual([p for p in self.home.rglob("*") if p.is_symlink() and not p.exists()], [])
        # Run the transitive Markdown dependency from the installed IDE tree alone.
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-c",
             "import sys; sys.path.insert(0, sys.argv[1]); "
             "from core.foundation.common.markdown import is_paragraph_line; "
             "assert is_paragraph_line(b'text') and not is_paragraph_line(b'# title')",
             self.home / ".codex/modules"],
            cwd=self.workspace, env=self.env, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_foreign_modules_link_keeps_legacy_consumer_alive(self):
        cursor = self.home / ".cursor"
        foreign = self.home / "private"
        foreign.mkdir()
        (foreign / "local.md").write_bytes(b"local")
        modules = cursor / "modules"
        modules.symlink_to(foreign)
        before = snapshot(foreign)
        token, plan, links, _ = self.preview()
        self.assertIn(str(cursor / "rules"), links["keep"])
        self.assertEqual(plan["keep"][OLD], "pending-consumer")
        self.assertNotIn(OLD, plan["delete"])
        self.install("--approve-migration", token)
        self.assertEqual(modules.readlink(), foreign)
        self.assertEqual(before, snapshot(foreign))
        # The remaining consumer pins every IDE alias of the same old leaf.
        for root in self.roots:
            self.assertEqual((root / "rules").readlink(), self.store / "rules")
            self.assertEqual((root / OLD).read_bytes(), self.java)
        self.assertEqual((self.home / ".codex" / NEW).read_bytes(), self.java)

    def test_metadata_failure_restores_previous_environment(self):
        token, *_ = self.preview()
        self.install("--approve-migration", token)
        state = self.store / ".agent-install/environment.json"
        ownership = self.store / ".agent-install/ownership.json"
        # Simulate a legacy shell install with an incomplete package environment.
        state.write_text(json.dumps(dict(version=1, roots=[], packages=[])))
        owners = json.loads(ownership.read_bytes())
        for item in owners["packages"]:
            item["target"] = str(self.home / item["target"])
        ownership.write_text(json.dumps(owners))
        before = {p: p.read_bytes() for p in (state, ownership, self.store / "manifest.lock",
                                              self.store / "platform-discovery.json")}
        self.env["AGENT_INSTALL_INJECT"] = "discovery"
        self.install(error="平台发现入口切换失败")
        self.assertEqual(before, {p: p.read_bytes() for p in before})
        del self.env["AGENT_INSTALL_INJECT"]
        self.install()
        self.check_metadata()

    def test_blocked_backup_rolls_back_six_ides(self):
        blocked = self.store / ".agent-install/backups"
        blocked.write_bytes(b"user file")
        token, plan, _, _ = self.preview()
        self.assertEqual(plan["delete"], [OLD])
        self.install("--approve-migration", token, error=str(blocked))
        self.assertEqual(blocked.read_bytes(), b"user file")
        self.assertEqual(self.old.read_bytes(), self.java)
        self.assertFalse(os.path.lexists(self.store / NEW))
        for name in ("manifest.lock", ".agent-install/ownership.json",
                     ".agent-install/environment.json", "platform-discovery.json"):
            self.assertFalse(os.path.lexists(self.store / name))
        for doc, original in self.docs.items():
            self.assertEqual(doc.read_bytes(), original)
            self.assertEqual((doc.parent / "rules").readlink(), self.store / "rules")
            self.assertFalse(os.path.lexists(doc.parent / "modules"), doc.parent)


if __name__ == "__main__":
    unittest.main()
