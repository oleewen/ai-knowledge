"""六个 IDE 的旧目录只提示，禁止自动转换。新环境核验受管链接和事务恢复。"""
import hashlib
import json
import os
from dataclasses import replace
from modules.platform.distribution.installation import Install, managed
from support import bash5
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

    def preview(self):
        before = snapshot(self.home)
        result = subprocess.run(
            [bash5(), INSTALL, "preview", "--home", self.home, "--meta", ROOT,
             "--packages", "core/engineering/contracts"],
            cwd=self.workspace, env=self.env, capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(snapshot(self.home), before)
        return result

    def assert_notice(self, result):
        self.assertRegex(result.stdout + result.stderr, "历史布局|旧目录|旧布局|旧记录",
                         "应提示历史布局并保留旧目录")
        if result.returncode == 0:
            plan = json.loads(result.stdout)
            self.assertNotIn("remove", plan["actions"].values())
            self.assertFalse(set(plan["changes"]) & set(snapshot(self.home)))

    def source(self, home):
        request = Install(home, meta=ROOT, packages=("core/engineering/contracts",))
        return replace(request.source(), ides=IDES)

    def test_approval_is_bound_to_unselected_ide_instructions(self):
        before = self.preview()
        doc = self.home / ".claude/CLAUDE.md"
        doc.write_bytes(self.docs[doc] + b"external edit\n")
        after = self.preview()
        self.assert_notice(before)
        self.assert_notice(after)
        if before.returncode == after.returncode == 0:
            self.assertNotEqual(json.loads(before.stdout)["approval"], json.loads(after.stdout)["approval"])
        self.assertEqual(doc.read_bytes(), self.docs[doc] + b"external edit\n")

    def test_upgrade_and_reinstall(self):
        with self.subTest(layout="legacy"):
            self.assert_notice(self.preview())
        # 不在旧目录上执行转换。独立空 HOME 覆盖六 IDE 重装与逐文件归属。
        home = self.home / "fresh"
        home.mkdir()
        source = self.source(home)
        plan = managed.preview(home, source)
        managed.apply(home, source, plan.digest)
        state = managed.read(home)
        self.assertEqual(state, plan.environment)
        self.assertEqual(state["ides"], sorted(IDES))
        self.assertEqual(state["lock"]["roots"],
                         [{"kind": "module", "name": "core/engineering/contracts", "constraint": None}])
        self.assertEqual(set(state["files"]), {".agents/modules/" + row["name"] + "/"
                                              for row in state["lock"]["packages"]})
        for prefix, files in state["files"].items():
            for name, expected in files.items():
                self.assertEqual(hashlib.sha256((home / prefix / name).read_bytes()).hexdigest(), expected["sha256"])
        before = snapshot(home)
        repeat = managed.preview(home, source)
        self.assertEqual(repeat.changes, {})
        managed.apply(home, source, repeat.digest)
        self.assertEqual(snapshot(home), before)
        self.assertEqual(managed.read(home), state)
        for ide in IDES:
            root = home / f".{ide}"
            self.assertTrue((root / "modules").is_symlink())
            self.assertTrue((root / NEW).samefile(home / ".agents" / NEW))
            self.assertEqual((root / NEW).read_bytes(), self.java)
            self.assertFalse(os.path.lexists(root / "skills"))
        self.assertEqual([p for p in home.rglob("*") if p.is_symlink() and not p.exists()], [])
        # Run the transitive Markdown dependency from the installed IDE tree alone.
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-c",
             "import sys; sys.path.insert(0, sys.argv[1]); "
             "from core.foundation.common.markdown import is_paragraph_line; "
             "assert is_paragraph_line(b'text') and not is_paragraph_line(b'# title')",
             home / ".codex/modules"],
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
        result = self.preview()
        self.assertEqual(modules.readlink(), foreign)
        self.assertEqual(before, snapshot(foreign))
        # The remaining consumer pins every IDE alias of the same old leaf.
        for root in self.roots:
            self.assertEqual((root / "rules").readlink(), self.store / "rules")
            self.assertEqual((root / OLD).read_bytes(), self.java)
        self.assertFalse(os.path.lexists(self.home / ".codex" / NEW))
        self.assert_notice(result)

    def test_metadata_failure_restores_previous_environment(self):
        state = self.home / managed.STATE
        state.write_text(json.dumps(dict(version=1, roots=[], packages=[])))
        for rel in ("manifest.lock", ".agent-install/ownership.json", "platform-discovery.json"):
            (self.store / rel).write_text(json.dumps(dict(packages=[dict(target=str(self.store / OLD))])))
        result = self.preview()
        self.assertNotEqual(result.returncode, 0)
        self.assert_notice(result)

    def test_blocked_backup_rolls_back_six_ides(self):
        blocked = self.store / ".agent-install/backups"
        blocked.write_bytes(b"user file")
        result = self.preview()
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
        self.assert_notice(result)

    def test_metadata_failure_restores_six_ide_links(self):
        home = self.home / "clean"
        home.mkdir()
        source = self.source(home)
        plan = managed.preview(home, source)

        def stop(name):
            if name == managed.STATE:
                for ide in IDES:
                    self.assertTrue((home / f".{ide}/modules").is_symlink())
                raise OSError("metadata")

        with self.assertRaisesRegex(OSError, "metadata"):
            managed.apply(home, source, plan.digest, checkpoint=stop)
        self.assertEqual(snapshot(home), {})
        managed.apply(home, source, plan.digest)
        self.assertEqual(managed.read(home), plan.environment)


if __name__ == "__main__":
    unittest.main()
