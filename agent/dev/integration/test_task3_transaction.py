"""增量任务 3：安装归属、平台发现入口与整批恢复。"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DIST = ROOT / "agent/modules/platform/distribution/src"
sys.path.insert(0, str(DIST))
from transaction import (  # noqa: E402
    begin_transaction, commit_transaction, rollback_transaction,
    transaction_paths, write_discovery, write_ownership,
)
from install_plan import build_install_plan  # noqa: E402

INSTALLER = ROOT / "agent/skills/agent-install/scripts/agent-install.sh"
APPLY_SH = ROOT / "agent/skills/docs-upgrade/scripts/lib/apply.sh"


def bash5():
    for p in ("/opt/homebrew/bin/bash", "/usr/local/bin/bash", shutil.which("bash") or ""):
        if p and Path(p).is_file():
            if subprocess.run([p, "-c", "(( BASH_VERSINFO[0] >= 5 ))"], capture_output=True).returncode == 0:
                return p
    raise AssertionError("缺少 Bash 5+")


def manifest(name: str, version: str = "2026.12.16.1", deps: dict[str, str] | None = None) -> str:
    lines = ["kind: module", f"name: {name}", f'version: "{version}"']
    if deps is not None:
        lines.append("dependencies:")
        for key, value in deps.items():
            lines.append(f'  {key}: "{value}"')
    lines += ["distribution:", "  include: [src/, manifest.yaml]"]
    return "\n".join(lines) + "\n"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def snap(root: Path):
    out = []
    if not root.exists():
        return out
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if p.is_symlink():
            out.append((rel, "link:" + os.readlink(p)))
        elif p.is_file():
            out.append((rel, p.read_bytes()))
        elif p.is_dir():
            out.append((rel + "/", b"dir"))
    return out


class Task3TransactionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="task3-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.catalog = self.root / "catalog"
        write(self.catalog / "modules/a/manifest.yaml", manifest("a"))
        write(self.catalog / "modules/a/src/a.txt", "new-a\n")
        self.store = self.root / "home/.agents"
        write(self.store / "modules/a/src/a.txt", "old-a\n")
        write(self.store / "manifest.lock", "old-lock\n")
        write(self.store / ".agent-install/ownership.json", '{"old": true}\n')
        write(self.store / "platform-discovery.json", '{"old": true}\n')
        self.plan = build_install_plan(self.catalog, ["a"], target=str(self.root / "home"))

    def test_ownership_failure_restores_packages_lock_ownership_discovery_and_links(self):
        backup = self.root / "backup"
        paths = transaction_paths(self.store, self.plan)
        paths += [self.root / "home/.codex/modules"]
        begin_transaction(backup, paths)
        write(self.store / "modules/a/src/a.txt", "new-a\n")
        write(self.store / "manifest.lock", "new-lock\n")
        write_ownership(self.store, self.plan)
        (self.root / "home/.codex").mkdir(parents=True)
        os.symlink(self.store / "modules", self.root / "home/.codex/modules")
        write_discovery(self.store, self.plan, ["codex"])
        before = snap(self.store) + snap(self.root / "home/.codex")
        # simulate ownership update failure after package/discovery changes
        rollback_transaction(backup)
        self.assertEqual((self.store / "modules/a/src/a.txt").read_text(), "old-a\n")
        self.assertEqual((self.store / "manifest.lock").read_text(), "old-lock\n")
        self.assertEqual((self.store / ".agent-install/ownership.json").read_text(), '{"old": true}\n')
        self.assertEqual((self.store / "platform-discovery.json").read_text(), '{"old": true}\n')
        self.assertFalse((self.root / "home/.codex/modules").exists())
        commit_transaction(backup)
        # successful retry
        backup2 = self.root / "backup2"
        begin_transaction(backup2, paths)
        write(self.store / "modules/a/src/a.txt", "new-a\n")
        write(self.store / "manifest.lock", "new-lock\n")
        write_ownership(self.store, self.plan)
        write_discovery(self.store, self.plan, ["codex"])
        commit_transaction(backup2)
        self.assertEqual((self.store / "modules/a/src/a.txt").read_text(), "new-a\n")
        self.assertEqual((self.store / "manifest.lock").read_text(), "new-lock\n")

    def test_forced_termination_leaves_backup_and_manual_restore_works(self):
        backup = self.root / "crash-backup"
        paths = transaction_paths(self.store, self.plan)
        begin_transaction(backup, paths)
        write(self.store / "modules/a/src/a.txt", "partial\n")
        write(self.store / "manifest.lock", "partial-lock\n")
        self.assertTrue((backup / "manifest.json").is_file())
        result = subprocess.run([sys.executable, str(DIST / "transaction.py"), "restore", str(backup)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.store / "modules/a/src/a.txt").read_text(), "old-a\n")
        self.assertEqual((self.store / "manifest.lock").read_text(), "old-lock\n")
        self.assertTrue((self.store / ".agent-install/ownership.json").is_file())
        self.assertTrue((self.store / "platform-discovery.json").is_file())

    def test_actual_install_entry_failure_injection_restores_all_state_and_retries(self):
        home = self.root / "live-home"
        workspace = home / "ws"
        env = dict(os.environ, HOME=str(home), AGENT_INSTALL_INJECT="ownership")
        result = subprocess.run(
            [bash5(), str(INSTALLER), "--meta", str(self.catalog), "--packages", "a",
             "--target", str(home), "--agents=codex", "--workspace", str(workspace)],
            capture_output=True, text=True, env=env,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse((home / ".agents/modules/a").exists())
        env["AGENT_INSTALL_INJECT"] = ""
        result = subprocess.run(
            [bash5(), str(INSTALLER), "--meta", str(self.catalog), "--packages", "a",
             "--target", str(home), "--agents=codex", "--workspace", str(workspace)],
            capture_output=True, text=True, env=env,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((home / ".agents/.agent-install/ownership.json").is_file())
        self.assertTrue((home / ".agents/platform-discovery.json").is_file())
        self.assertTrue((home / ".codex/skills").is_dir())
        self.assertTrue((home / ".agents/platform-discovery.json").is_file())

    def test_actual_upgrade_entry_injection_restores_ownership_and_discovery(self):
        target = self.root / "upgrade-target"
        write(target / "modules/a/src/a.txt", "old-a\n")
        write(target / "manifest.lock", "old-lock\n")
        write(target / ".agent-install/ownership.json", '{"old": true}\n')
        write(target / "platform-discovery.json", '{"old": true}\n')
        plan = self.root / "upgrade-plan"
        write(plan / "files/modules/a/src/a.txt", "new-a\n")
        import hashlib
        digest = hashlib.sha256(b"new-a\n").hexdigest()
        write(plan / "order", f"modules/a/src/a.txt\t{digest}\n")
        write(plan / "manifest.lock", "new-lock\n")
        script = f'''
set -euo pipefail
source {APPLY_SH}
apply_package_switch {target} {plan}
'''
        for inject, marker in [("ownership", "归属"), ("discovery", "发现")]:
            before = snap(target)
            env = dict(os.environ, DOCS_UPGRADE_INJECT=inject, DOCS_UPGRADE_TRANSACTION_TARGET=str(target))
            result = subprocess.run([bash5(), "-c", script], capture_output=True, text=True, env=env)
            self.assertNotEqual(result.returncode, 0, inject)
            self.assertEqual(snap(target), before, inject)


if __name__ == "__main__":
    unittest.main()
