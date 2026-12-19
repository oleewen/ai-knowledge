"""Exercise independent Agent foundation packages without sibling providers."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml


FOUNDATION = Path(__file__).resolve().parents[2] / "modules/core/foundation"


class AgentPackages(unittest.TestCase):
    def test_minimal_installations(self):
        for name in ("config", "workspace", "resources", "cli"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as work:
                root = Path(work)
                packages = ["agent/" + name]
                if name == "workspace":
                    packages.append("agent/config")
                if name != "cli":
                    packages.append("common/filesystem")
                for package in packages:
                    source = FOUNDATION / package
                    manifest = yaml.safe_load((source / "manifest.yaml").read_text())
                    self.assertEqual(manifest["name"], "core/foundation/" + package)
                    target = root / "modules" / manifest["name"]
                    target.mkdir(parents=True)
                    for item in manifest["distribution"]["include"]:
                        shutil.copyfile(source / item, target / item)
                shutil.copytree(FOUNDATION / "agent" / name / "tests", root / "tests")
                result = subprocess.run(
                    [sys.executable, "-I", "-B", "-c",
                     "import sys,unittest;sys.path.insert(0,'.');"
                     "suite=unittest.defaultTestLoader.discover('tests');"
                     "assert suite.countTestCases();"
                     "sys.exit(not unittest.TextTestRunner().run(suite).wasSuccessful())"],
                    cwd=work, text=True, capture_output=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
