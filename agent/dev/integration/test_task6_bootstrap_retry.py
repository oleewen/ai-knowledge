"""I05 · complete history and verified Agent prerequisites."""
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch
from contextlib import redirect_stderr
from io import StringIO

import yaml

import bootstrap

from modules.platform.distribution.installation import managed, source_install
from support import install_entry
from task6_support import BOOTSTRAP, Task6BootstrapCase, bash5


class Task6BootstrapRetryTests(Task6BootstrapCase):
    def setUp(self):
        super().setUp()
        for repo in (self.project,):
            subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
            subprocess.run(["git", "-C", str(repo), "remote", "add", "origin",
                            "https://example.invalid/project.git"], check=True)

    def install_fixture(self):
        request = source_install.Install(self.home, meta=self.meta, packages=("sample",))
        request.apply(request.preview()["approval"], gate=lambda _: "isolated-round")

    def test_agent_success_and_docs_failure_preserves_agent_and_retry_continues(self):
        release = self.publish()
        target = self.project / "docs"
        target.write_text("protected")
        args = ["bootstrap.sh", "--components=both", "--agents=codex", "--packages=sample",
                "--meta", str(self.meta), "--doc-target", str(target)]
        real_run = subprocess.run

        # 预览批准已绑定回归指纹。在隔离进程执行原入口，只替代递归的套件运行。
        def isolated(command, **kwargs):
            if "apply" not in command:
                return real_run(command, **kwargs)
            self.assertIn("--approve", command)
            self.assertEqual(command[command.index("--home") + 1], str(self.home.resolve()))
            self.assertEqual(command[command.index("--packages") + 1], "sample")
            self.assertEqual(command[command.index("--meta") + 1], str(self.meta))
            with patch.dict(os.environ, HOME=str(self.root)), patch.object(subprocess, "run", real_run):
                return install_entry(self.meta, self.home.resolve(), "apply", "--packages", "sample",
                                     "--approve", command[command.index("--approve") + 1])

        error = StringIO()
        with patch.dict(os.environ, HOME=str(self.home)), patch.object(sys, "argv", args), \
                patch.object(subprocess, "run", isolated), redirect_stderr(error):
            self.assertEqual(bootstrap.main(bootstrap.arguments()), 1)
        self.assertIn("部分完成", error.getvalue())
        self.assertEqual(target.read_text(), "protected")
        entry = self.home / ".codex/skills/sample/SKILL.md"
        self.assertTrue(entry.is_file())
        stamp = entry.stat().st_mtime_ns
        target.rename(self.project / "protected")
        config = self.project / ".docsconfig"
        knowledge = target / "knowledge.yaml"

        both = ("--components=both", "--agents=codex", "--packages=sample",
                "--doc-target", str(target))
        preview = self.run_bs(*both, "--preview")
        self.assertIn("预览 agent-install", preview.stdout)
        self.assertIn("预览 kb-init", preview.stdout)
        self.assertNotEqual(preview.returncode, 0)
        self.assertIn("--components=docs", preview.stderr)
        self.assertIn("--components=docs", self.run_bs(*both).stderr)
        self.assertFalse(config.exists())
        self.assertFalse(knowledge.exists())

        def retry(path=target):
            return self.run_bs("--components=docs", "--doc-target", str(path))

        self.assertNotEqual(retry(self.project / "other").returncode, 0)
        self.assertFalse(config.exists())
        self.assertFalse(knowledge.exists())
        saved = self.root / "saved-skill"
        for drift in ("edited", "missing"):
            with self.subTest(drift=drift):
                entry.rename(saved)
                if drift == "edited":
                    entry.write_text("local edit")
                try:
                    result = retry()
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("SKILL.md", result.stderr)
                    self.assertFalse(config.exists())
                    self.assertFalse(target.exists())
                    if drift == "edited":
                        self.assertEqual(entry.read_text(), "local edit")
                finally:
                    saved.replace(entry)
        state = self.home / managed.STATE
        original = state.read_bytes()
        alternate = dict(json.loads(original), ides=[], links={})
        state.write_text(json.dumps(alternate))
        self.assertEqual(managed.read(self.home)["ides"], [])
        self.assertNotEqual(retry().returncode, 0)
        self.assertFalse(config.exists())
        state.write_bytes(original)
        for filename in (managed.STATE, managed.LOCK):
            record = self.home / filename
            original = record.read_bytes()
            record.write_bytes(b"{}")
            self.assertNotEqual(retry().returncode, 0)
            self.assertFalse(config.exists())
            record.write_bytes(original)
        # Both records can be internally valid yet describe another combination.
        backup = self.root / "saved"
        self.home.rename(backup)
        self.home.mkdir()
        (self.meta / "agent/skills/sample/SKILL.md").write_text("---\nname: sample\n---\nchanged")
        self.install_fixture()
        self.assertNotEqual(managed.read(self.home)["lock"], managed.read(backup)["lock"])
        self.assertNotEqual(retry().returncode, 0)
        self.assertFalse(config.exists())
        self.home.rename(self.root / "alternate")
        backup.rename(self.home)
        result = retry()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("agent-install", result.stdout)
        self.assertEqual(stamp, entry.stat().st_mtime_ns)
        self.assertFalse(config.exists())
        self.assertFalse((target / "knowledge-links.yaml").exists())
        self.assertEqual({p.name for p in target.iterdir()}, {"knowledge.yaml", "README.md"})
        metadata = yaml.safe_load(knowledge.read_bytes())
        self.assertTrue(metadata["id"].startswith("KB-"))
        self.assertEqual(metadata["schemaVersion"], "1.0.0")
        self.assertFalse({"parent", "children", "references"} & set(metadata))

    def test_missing_agent_does_not_retain_source(self):
        self.publish()
        workspace = self.root / "workspace"
        result = subprocess.run(
            [bash5(), str(BOOTSTRAP), "--components=docs", "--workspace", str(workspace),
             "--doc-target", str(self.project / "docs")],
            env=dict(os.environ, HOME=str(self.home), GIT_REPO_URL=self.meta.as_uri(),
                     GIT_REF="HEAD", AGENT_INSTALL_PYTHON=sys.executable),
            capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(workspace.exists())

    def test_remote_bootstrap_initializes_without_release_baseline(self):
        self.publish()
        self.install_fixture()
        for ref in ("HEAD", "main"):
            with self.subTest(ref=ref):
                workspace = self.root / ref
                project = workspace / "consumer"
                project.mkdir(parents=True)
                subprocess.run(["git", "-C", str(project), "init", "-q"], check=True)
                subprocess.run(["git", "-C", str(project), "remote", "add", "origin",
                                "https://example.invalid/consumer.git"], check=True)
                target = project / "docs"
                result = subprocess.run(
                    [bash5(), str(BOOTSTRAP), "--components=docs", "--workspace", str(workspace),
                     "--doc-target", str(target), "--name", "消费库", "--layer", "application"],
                    env=dict(os.environ, HOME=str(self.home), GIT_REPO_URL=self.meta.as_uri(),
                             GIT_REF=ref, PYTHONPATH="", AGENT_INSTALL_PYTHON=sys.executable),
                    capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("远端未核实", result.stdout)
                self.assertFalse((project / ".docsconfig").exists())
                self.assertFalse((target / "knowledge-links.yaml").exists())
                self.assertEqual({p.name for p in target.iterdir()},
                                 {"knowledge.yaml", "README.md"})
                metadata = yaml.safe_load((target / "knowledge.yaml").read_bytes())
                self.assertEqual((metadata["name"], metadata["layer"],
                                  metadata["schemaVersion"]),
                                 ("消费库", "application", "1.0.0"))
                self.assertTrue(metadata["id"].startswith("KB-"))
