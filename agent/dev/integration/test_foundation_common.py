"""Exercise Foundation public APIs with only their runtime closure installed."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml

AGENT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(AGENT / "dev/tooling"))
from foundation_shell import LIB, SECTIONS, render

COMMON = AGENT / "modules/core/foundation/common"


class CommonTests(unittest.TestCase):
    def test_legacy_assemblies(self):
        for name in SECTIONS:
            with self.subTest(file=name):
                self.assertEqual((LIB / name).read_text(), render(name))

    def test_public_consumers(self):
        for name in ("runtime", "filesystem", "logging", "git", "markdown"):
            with self.subTest(package=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                for package in (["runtime", "git"] if name == "git" else [name]):
                    source = COMMON / package
                    data = yaml.safe_load((source / "manifest.yaml").read_text())
                    self.assertEqual(data["name"], "core/foundation/common/" + package)
                    self.assertEqual(list(data["dependencies"]),
                                     ["core/foundation/common/runtime"] if package == "git" else [])
                    dest = root / "modules" / data["name"]
                    dest.mkdir(parents=True)
                    for item in data["distribution"]["include"]:
                        shutil.copyfile(source / item, dest / item)
                    for export in data["exports"].values():
                        self.assertTrue((dest / export).is_file())
                tests = root / "tests"
                shutil.copytree(COMMON / name / "tests", tests)
                proc = subprocess.run([sys.executable, "-I", "-B", "-c", PROBE],
                                      cwd=root, capture_output=True, text=True,
                                      env={"HOME": tmp, "PATH": os.environ["PATH"],
                                           "LC_ALL": "C"}, timeout=30)
                self.assertEqual(proc.returncode, 0, proc.stderr)


PROBE = """
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
suite = unittest.defaultTestLoader.discover("tests")
assert suite.countTestCases()
result = unittest.TextTestRunner().run(suite)
sys.exit(not result.wasSuccessful())
"""
