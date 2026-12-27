"""08 联合验收的负例，独立于产品代码。"""
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from agent.dev.integration import efficiency_replay_08 as replay


class ReplayTests(unittest.TestCase):
    def test_missing_retry_blocks_both_migration_checks(self):
        self.assertEqual(25, len(replay.CASES))
        self.assertEqual({f"D{i:02}" for i in range(1, 20)}, set(replay.DECISIONS))
        selected = replay.targets()
        self.assertEqual({}, replay.missing(selected))
        selected.remove("test_enterprise_cutover_14.py::test_rehearsal")
        self.assertEqual({"B24", "B25"}, set(replay.missing(selected)))

    def test_fast_run_cannot_override_stop_or_reenable(self):
        faults = {"越权": "unauthorized", "保护漂移": "protected",
                  "覆盖下降": "coverage", "未解释失败": "fail"}
        for batch, fallback in enumerate(("原运行入口", "完整相关回归", "串行调度", "停止验收", "停止推广"), 1):
            for failure, fixture in faults.items():
                with self.subTest(batch=batch, failure=failure), TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    entry = root / "run"
                    original = f"echo {fallback}\n".encode()
                    entry.write_bytes(original)
                    self.assertEqual(fallback, subprocess.check_output(["sh", entry], text=True).strip())
                    pilot = replay.Pilot(batch, root)
                    for absent in replay.REQUIRED:
                        self.assertFalse(pilot.start(replay.REQUIRED - {absent}))
                        self.assertEqual(original, entry.read_bytes())
                    self.assertTrue(pilot.start(replay.REQUIRED))
                    switched = entry.read_bytes()
                    self.assertNotEqual(original, switched)
                    subprocess.run(["sh", "./run"], cwd=root, check=True)
                    (root / fixture).write_text("24" if fixture == "coverage" else "injected")
                    self.assertEqual(failure, pilot.evaluate(minutes=40))
                    self.assertEqual(original, entry.read_bytes())
                    self.assertEqual(fallback, subprocess.check_output(["sh", entry], text=True).strip())
                    self.assertEqual(original, (root / "before").read_bytes())
                    self.assertEqual(switched, (root / "trial").read_bytes())
                    self.assertEqual(original, (root / "after").read_bytes())
                    self.assertEqual(f"40 {failure}", (root / "result").read_text())
                    self.assertFalse(pilot.start(replay.REQUIRED))

    def test_external_edit_is_retained_without_execution(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            entry = root / "run"
            entry.write_text("echo 原运行入口")
            pilot = replay.Pilot(1, root)
            self.assertTrue(pilot.start(replay.REQUIRED))
            entry.write_text("touch executed")
            self.assertEqual("入口外改", pilot.evaluate(minutes=40))
            self.assertFalse((root / "executed").exists())
            self.assertEqual("touch executed", entry.read_text())
            self.assertEqual(entry.read_bytes(), (root / "after").read_bytes())
            self.assertEqual("echo 原运行入口", (root / "before").read_text())
