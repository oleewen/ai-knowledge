import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

import yaml

from entry_fixture import ENTRY, ROOT, EntrypointFixture


class PublicTools(EntrypointFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.home = self.base / "agents"
        package = Path("modules/knowledge/federation")
        self.domain = self.home / package
        source = ROOT / "agent" / package
        spec = yaml.safe_load((source / "manifest.yaml").read_text())
        self.exports = spec["exports"]
        for name in spec["distribution"]["include"]:
            src, dst = source / name, self.domain / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)
        for name in ("instance", "ontology"):
            shutil.copytree(source.parent / name, self.domain.parent / name,
                            ignore=shutil.ignore_patterns("tests", "__pycache__"))
        shutil.copytree(ROOT / "agent/modules/core/foundation/common",
                        self.home / "modules/core/foundation/common",
                        ignore=shutil.ignore_patterns("tests", "__pycache__"))
        self.manifest = self.source / "knowledge-links.yaml"

    def invoke(self, entry, *args):
        interpreter = "/opt/homebrew/bin/bash" if entry.suffix == ".sh" else sys.executable
        return subprocess.run([interpreter, entry, *args], cwd=self.source.parent,
                              env={**os.environ, "PYTHONPATH": "", "HOME": str(self.base)},
                              capture_output=True, text=True)

    def test_preview_preserves_manifest(self):
        before = self.manifest.read_bytes()
        result = self.invoke(self.domain / self.exports["write"], "direct", "--dependency-add",
                             "--target", self.target.parent, "--entity-id", "SYS-A", "--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.manifest.read_bytes(), before)

    def test_link_and_legacy_check_agree(self):
        link = self.domain / self.exports["link"]
        result = self.invoke(link, "--link", "--target", self.target.parent)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.source / "system-slots/system-provider").is_symlink())
        check = self.invoke(link, "--check")
        self.assertEqual(check.returncode, 0, check.stderr)
        old = self.invoke(ENTRY, "--check")
        self.assertEqual((old.returncode, old.stdout, old.stderr),
                         (check.returncode, check.stdout, check.stderr))

    def test_external_edit_blocks_write_and_recovery(self):
        write = self.domain / self.exports["write"]
        baseline = self.invoke(write, "fingerprint", self.manifest)
        self.assertEqual(baseline.returncode, 0, baseline.stderr)
        args = ("meta-upsert", self.source, self.base / "meta", "${WORK_SPACE}/meta",
                "solution", "--baseline", baseline.stdout)
        preview = self.invoke(write, *args, "--dry-run")
        self.assertEqual(preview.returncode, 0, preview.stderr)
        backup = self.base / "backup"
        shutil.copy2(self.manifest, backup)
        edited = b"links: []\n# external edit\n"
        self.manifest.write_bytes(edited)
        self.assertNotEqual(self.invoke(write, *args).returncode, 0)
        self.assertEqual(self.manifest.read_bytes(), edited)
        result = subprocess.run([sys.executable, "-I", "-c", """
import json, sys
sys.path.insert(0, sys.argv[1])
from modules.knowledge.federation import recovery
try:
    recovery.rollback(sys.argv[2], sys.argv[3], authorized=True,
                      expected=json.loads(sys.argv[4]))
except recovery.RecoveryError:
    sys.exit(0)
sys.exit(1)
""", self.home, backup, self.manifest, baseline.stdout], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.manifest.read_bytes(), edited)
