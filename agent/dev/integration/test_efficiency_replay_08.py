"""08 联合验收的负例，独立于产品代码。"""
import unittest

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
        for batch, fallback in enumerate(("原运行入口", "完整相关回归", "串行调度", "停止验收", "停止推广"), 1):
            for failure in ("越权", "保护漂移", "覆盖下降", "未解释失败"):
                with self.subTest(batch=batch, failure=failure):
                    pilot = replay.Pilot(batch)
                    for absent in replay.REQUIRED:
                        self.assertFalse(pilot.start(replay.REQUIRED - {absent}))
                    self.assertTrue(pilot.start(replay.REQUIRED))
                    pilot.evaluate([failure], minutes=40)
                    self.assertEqual(fallback, pilot.entry)
                    self.assertEqual([(40, (failure,))], pilot.evidence)
                    self.assertFalse(pilot.start(replay.REQUIRED))
