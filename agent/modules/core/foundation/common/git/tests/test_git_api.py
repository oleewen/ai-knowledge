from pathlib import Path
import subprocess
import tempfile
from unittest import TestCase
from modules.core.foundation.common.git import inspect


class GitTests(TestCase):
    def test_temp_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(subprocess.CalledProcessError):
                inspect(tmp)
            subprocess.run(["git", "init", "-q", tmp], check=True)
            subprocess.run(["git", "-C", tmp, "remote", "add", "other", "local/path"], check=True)
            (Path(tmp) / "a b").touch()
            status = inspect(tmp)
            self.assertIsNone(status["commit"])
            self.assertEqual(status["remote"], "local/path")
            self.assertIn(b"?? a b", status["status"])
            self.assertFalse((Path(tmp) / ".git/index").exists())
