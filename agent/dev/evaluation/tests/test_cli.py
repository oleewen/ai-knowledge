import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
RUN = ROOT / "agent/dev/evaluation/run.sh"


class RoutingContractCLI(unittest.TestCase):
    def test_routing_contract_entry_passes(self):
        result = subprocess.run(["bash", str(RUN), "--routing-contract"], cwd=ROOT,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS routing contract", result.stdout)

    def test_removed_model_options_fail_clearly(self):
        for option in ("--behavior", "--scenarios", "--executor", "--model"):
            result = subprocess.run(["bash", str(RUN), option], cwd=ROOT,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertIn("unrecognized arguments", result.stderr)


if __name__ == "__main__":
    unittest.main()
