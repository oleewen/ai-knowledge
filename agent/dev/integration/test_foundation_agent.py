"""Exercise independent Agent foundation packages without sibling providers."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from support import isolated_install


FOUNDATION = Path(__file__).resolve().parents[2] / "modules/core/foundation"


class AgentPackages(unittest.TestCase):
    def test_minimal_installations(self):
        for name in ("config", "workspace", "resources", "cli"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as work:
                home = Path(work)
                root = home / ".agents"
                module = "core/foundation/agent/" + name
                expected = {module}
                if name == "workspace":
                    expected.update({"core/foundation/agent/config", "core/foundation/scripts/lib"})
                if name != "cli":
                    expected.add("core/foundation/common/filesystem")
                if name in ("cli", "resources"):
                    expected.add("core/development/packaging")
                result = isolated_install(FOUNDATION.parents[3], home, module)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual({p.parent.relative_to(root / "modules").as_posix()
                                  for p in root.rglob("manifest.yaml")}, expected)
                shutil.copytree(FOUNDATION / "agent" / name / "tests", root / "tests")
                result = subprocess.run(
                    [sys.executable, "-I", "-B", "-c",
                     "import sys,unittest;sys.path.insert(0,'.');"
                     "suite=unittest.defaultTestLoader.discover('tests');"
                     "assert suite.countTestCases();"
                     "sys.exit(not unittest.TextTestRunner().run(suite).wasSuccessful())"],
                    cwd=root, text=True, capture_output=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
