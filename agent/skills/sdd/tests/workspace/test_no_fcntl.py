import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).resolve().parents[2] / "scripts" / "sdd.py"
BOOT = """
import runpy, sys
sys.modules['fcntl'] = None
sys.argv.pop(0)
runpy.run_path(sys.argv[0], run_name='__main__')
"""


class MissingFcntlTest(unittest.TestCase):
    def test_read_only_without_fcntl(self):
        with tempfile.TemporaryDirectory() as root:
            feature = Path(root) / "spec-demo"
            (feature / "issues").mkdir(parents=True)
            (feature / "spec.md").touch()

            def invoke(action, *args):
                return subprocess.run(
                    [sys.executable, "-B", "-c", BOOT, str(CLI), action,
                     "--root", root, feature.name, *args],
                    cwd=root, capture_output=True, text=True,
                )

            for action in ("check", "status"):
                result = invoke(action)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(json.loads(result.stdout)["ok"])

            result = invoke("acquire", "--workspace", root, "--run", "demo")
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stderr, "")
            payload = json.loads(result.stdout)
            self.assertFalse(payload["ok"])
            self.assertIn("fcntl", payload["errors"][0]["message"])
            self.assertEqual(set(Path(root).rglob("*")), {
                feature, feature / "issues", feature / "spec.md",
            })

            marker = feature / ".publish-pending.json"
            marker.touch()
            result = invoke("status")
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertIn(marker.name, payload["publication_blocker"])
            self.assertEqual(payload["ready"], [])
            self.assertEqual(payload["state"], "blocked")
