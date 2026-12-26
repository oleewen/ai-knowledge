import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

TOOL = Path(__file__).with_name("compare.py")


class Comparison(unittest.TestCase):
    def test_delivery_rule(self):
        for local, incoming, status, code in [
            ("review", "publish", "upstream", 0),
            ("approve", "review", "local", 0),
            ("approve", "publish", "conflict", 1),
        ]:
            with self.subTest(status=status), TemporaryDirectory() as tmp:
                roots = [Path(tmp, name) for name in ("base", "local", "new")]
                for root, rule in zip(roots, ("review", local, incoming)):
                    root.mkdir()
                    (root / "delivery.md").write_text(rule + "\n")
                result = subprocess.run(
                    [sys.executable, "-B", TOOL, *roots], capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertIn(status + " delivery.md", result.stdout)
                self.assertIn("-review", result.stdout)
                for rule in {local, incoming} - {"review"}:
                    self.assertIn("+" + rule, result.stdout)
                self.assertEqual((roots[1] / "delivery.md").read_text(), local + "\n")


if __name__ == "__main__":
    unittest.main()
