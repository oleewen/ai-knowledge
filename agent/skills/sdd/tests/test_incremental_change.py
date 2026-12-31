import unittest

import test_ownership


class IncrementalChange(unittest.TestCase):
    setUp = test_ownership.Ownership.setUp
    ticket = test_ownership.Ownership.ticket
    invoke = test_ownership.Ownership.invoke
    call = test_ownership.Ownership.call

    def test_pause_only_consumers_and_require_a_reason_for_each_result(self):
        from scripts.lib.change import plan

        for key, deps in {"01": [], "02": ["01"], "03": ["02"], "04": []}.items():
            path = self.ticket(key, deps)
            path.write_text(path.read_text().replace("pending", "resolved"))
        decisions = {"01": ("rework", "退款范围扩大"), "02": ("reverify", "复测退款查询"),
                     "03": ("unaffected", "仅展示订单号")}
        result = plan(self.feature, ["01"], decisions)
        self.assertEqual(result["pause"], ["01", "02", "03"])
        self.assertEqual(result["reopen"], ["01"])
        self.assertEqual(result["reverify"], ["02"])
        self.assertEqual(result["unaffected"], ["03"])
        for invalid in ({}, dict(decisions, **{"03": ("unaffected", " ")})):
            with self.assertRaises(ValueError):
                plan(self.feature, ["01"], invalid)
