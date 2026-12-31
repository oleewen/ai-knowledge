"""Shared workspace and CLI fixtures for stage tests."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from delivery import test_archive


CLI = Path(__file__).resolve().parents[2] / "scripts/sdd.py"
DATA = dict(stage="impact", version="abc", dependencies={"base": "123"},
            result="blocked", basis=["pytest failed"], body="关键验证缺口")


class StageCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def run_cli(self, *args, data="", cwd=None, expected=0, python_args=()):
        run = subprocess.run([sys.executable, "-B", *python_args, CLI, *args],
                             cwd=cwd or self.root, input=data, text=True, capture_output=True)
        self.assertEqual(run.returncode, expected, run.stderr + run.stdout)
        return run.stdout


class EvidenceCase(StageCase):
    def call(self, *args, cwd=None, expected=0, data=DATA):
        return json.loads(self.run_cli(*args, "--workspace", self.root, cwd=cwd,
                                       data=json.dumps(data), expected=expected))


class ArchiveFixture:
    # Reuse only the archive fixture without inheriting its test cases.
    setUp = test_archive.Archive.setUp
    ticket = test_archive.Archive.ticket
    record = test_archive.Archive.record
    write = test_archive.Archive.write
    snapshot = test_archive.Archive.snapshot
    archive = test_archive.Archive.archive
