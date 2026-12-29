"""隔离安装后从消费工程运行应用维护、回执和联邦查询。"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from modules.core.foundation.common.filesystem import transaction as tx
from release_support import _sha, _snapshot
from support import copy_meta_tree
from test_isolated_skill_install import REPO, _install, bash5


class ApplicationRelease(unittest.TestCase):
    def test_installed_consumer(self):
        with tempfile.TemporaryDirectory(prefix="application-release-") as tmp:
            home, workspace, source = [Path(tmp) / p for p in ("home", "workspace", "source")]
            home.mkdir()
            workspace.mkdir()
            copy_meta_tree(REPO, source)
            installer = source / "agent/skills/agent-install/scripts/agent-install.sh"
            result, _ = _install(bash5(), installer, home, workspace, "kn-build,kn-distill,kn-archive")
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            installed = home / ".agents"
            env = dict(os.environ, HOME=str(home), PYTHONPATH=str(installed),
                       PYTHONDONTWRITEBYTECODE="1")
            for skill, case in (("kn-build", "test_maintenance"), ("kn-distill", "test_receipts")):
                tests = workspace / skill / "tests"
                tests.mkdir(parents=True)
                shutil.copy(REPO / "agent/skills" / skill / "tests" / (case + ".py"), tests)
            for skill in ("kn-build", "kn-distill", "kn-archive"):
                (workspace / skill).mkdir(exist_ok=True)
                (workspace / skill / "scripts").symlink_to(installed / "skills" / skill / "scripts")
            source.rename(home / "offline")
            for case in ("test_cancellation_replay.py", "application_consumer_16.py"):
                shutil.copy(Path(__file__).with_name(case), workspace)
            self.consume(workspace, env)
            self.rollback(installed, workspace)
            self.consume(workspace, env)

    def consume(self, workspace, env):
        for args in (["test_cancellation_replay", "application_consumer_16"],
                     ["discover", "-s", "kn-build/tests"],
                     ["discover", "-s", "kn-distill/tests"]):
            run = subprocess.run([sys.executable, "-m", "unittest", *args],
                                 cwd=workspace, env=env, capture_output=True, text=True)
            self.assertEqual(0, run.returncode, run.stderr)
            self.assertNotIn("Ran 0 tests", run.stderr)

    def rollback(self, installed, workspace):
        before = _snapshot(installed)
        payload = workspace / "failed-release"
        relative = "skills/kn-build/scripts/maintain.py"
        candidate = payload / "files" / relative
        candidate.parent.mkdir(parents=True)
        candidate.write_bytes(b"raise SystemExit(99)\n")
        (payload / "order").write_text(f"{relative}\t{_sha(candidate.read_bytes())}\n")
        (payload / "manifest.lock").write_bytes(b"candidate-lock\n")
        changes = {relative: tx.File(candidate.read_bytes()),
                   "manifest.lock": tx.File((payload / "manifest.lock").read_bytes())}

        def reject():
            self.assertEqual((installed / relative).read_bytes(), candidate.read_bytes())
            self.assertEqual((installed / "manifest.lock").read_bytes(), b"candidate-lock\n")
            raise ValueError("安装校验失败")

        with self.assertRaisesRegex(ValueError, "安装校验失败") as failure:
            tx.commit(installed, changes, tx.snapshot(installed, changes), verify=reject)
        (payload / "failure.log").write_text(str(failure.exception))
        self.assertEqual(before, _snapshot(installed))
        self.assertEqual(b"raise SystemExit(99)\n", candidate.read_bytes())
        if directory := os.environ.get("APPLICATION_RELEASE_EVIDENCE"):
            shutil.copytree(payload, directory)
            shutil.copy(installed / "manifest.lock", Path(directory) / "restored.lock")

    def test_retired_constraints_are_absent(self):
        retired = ("agg_dms_one_to_one", "dms_requires_ab", "ab_unique_dms",
                   "evt_only_dms", "de_parent_agg", "entry_unique_as")
        scan = subprocess.run(["git", "grep", "-nFw", *[arg for key in retired for arg in ("-e", key)],
                               "--", "agent/modules", "agent/skills"], cwd=REPO,
                              capture_output=True, text=True)
        self.assertEqual(1, scan.returncode, scan.stdout + scan.stderr)
