import sys
from unittest import TestCase
from modules.core.foundation.common.runtime import select, run


class RuntimeTests(TestCase):
    def test_candidates(self):
        self.assertEqual(select("python", ["missing-executable", sys.executable]), sys.executable)
        self.assertTrue(select("bash"))
        with self.assertRaises(FileNotFoundError):
            select("python", ["no-interpreter"])

    def test_exit_and_stdin(self):
        result = run([sys.executable, "-c", "import sys;print(input() if False else sys.stdin.read());sys.exit(7)"])
        self.assertEqual(result.returncode, 7)
        self.assertEqual(result.stdout.strip(), b"")
