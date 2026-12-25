"""Static gate must fail visibly when its YAML parser dependency is unavailable."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTING = Path(__file__).resolve().parents[1]
STATIC_CHECK = TESTING / "static-check.sh"


class StaticCheckTests(unittest.TestCase):
    def test_missing_yaml_dependency_fails_with_remediation(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            blocker = base / "blocker"
            blocker.mkdir()
            (blocker / "yaml.py").write_text("raise ImportError('simulated missing yaml')\n", encoding="utf-8")
            wrapper = base / "python-without-yaml"
            wrapper.write_text(
                "#!/bin/sh\n"
                f'PYTHONPATH="{blocker}${{PYTHONPATH:+:$PYTHONPATH}}" exec "{sys.executable}" "$@"\n',
                encoding="utf-8",
            )
            wrapper.chmod(0o755)
            env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
            env.update(
                KNOWLEDGE_PYTHON=str(wrapper),
                TEST_PYTHON=str(wrapper),
                GIT_CONFIG_GLOBAL=os.devnull,
                GIT_CONFIG_NOSYSTEM="1",
            )
            result = subprocess.run(
                ["bash", str(STATIC_CHECK)],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            combined = result.stdout + result.stderr
            self.assertIn("yaml", combined)
            self.assertIn("bootstrap-env.sh", combined)


if __name__ == "__main__":
    unittest.main()
