import tempfile
import unittest
from pathlib import Path

from scripts.lib import consensus


class ConsensusTests(unittest.TestCase):
    def test_pinned_revisions_survive_reordering_and_additions(self):
        draft = """| D10 | 甲  乙 |
| D9@r2 | 新 |
| D9@r1 → r2 | 扩大范围 | 旧 |
"""
        expected = "003493bb9c0280684f26e0635237f2588d1ae6310c220ac384065d974964b8be"
        self.assertEqual(consensus.trace(draft, "D9～D10"), (expected, {"D9"}))
        self.assertEqual(consensus.trace(draft + "| D11 | 无关 |", "D10、D9@r1")[0], expected)
        for bad in (draft.split("→")[0], draft + "| D10 | 冲突 |"):
            with self.assertRaises(ValueError):
                consensus.trace(bad, "D9～D10")

    def test_resume_and_replay_without_overwriting_external_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            item = ("D9", "已确认", "旧", "用户确认", "退款")
            def save(version=None, *items, **options):
                return consensus.save(root, "refund", "退款", version, items or [item],
                                      sdd=options.pop("sdd", True), **options)

            for flags in (dict(sdd=False), dict(read_only=True), dict(no_write=True)):
                self.assertIsNone(save(**flags))
            self.assertIsNone(save(None, ("D8", "未决", "金额", "待查", "退款")))
            self.assertEqual(list(root.iterdir()), [])
            path, first, ids, pending = save()
            self.assertEqual((ids, pending), (["D9@r1"], []))
            self.assertEqual(save(first)[1], first)
            old = path.read_bytes()
            pinned = consensus.trace(old.decode(), "D9")[0]
            update = ("D9", "已确认", "新", "审计要求", "退款")
            args = [update, ("D8", "延期", "金额", "待查", "退款"),
                    ("D7", "否决", "免审", "不合规", "退款")]
            _, second, ids, pending = save(first, *args)
            self.assertEqual(pending, ["D8"])
            self.assertEqual(save(second, *args)[1], second)
            self.assertTrue(path.read_bytes().startswith(old))
            self.assertEqual(consensus.trace(path.read_text(), "D9"), (pinned, {"D9"}))
            self.assertFalse(consensus.trace(path.read_text(), "D9@r2")[1])
            with self.assertRaises(ValueError):
                consensus.save(root, "refund", "其他", second, args, sdd=True)
            path.write_text("外改")
            with self.assertRaises(ValueError):
                save(second)
            self.assertEqual(path.read_text(), "外改")

    def test_new_shared_constraint_checks_actual_consumption(self):
        behaviors = {
            "退款/B1": ("D1", {"资金"}, True),
            "申诉/B2": ("", {"资金"}, False),
            "申诉/B3": ("", {"申诉"}, True),
            "通知/B4": ("D2", {"邮件"}, True),
            "通知/B7": ("", {"邮件"}, None),
            "未知/B5": ("", None, None),
            "结算/B6": ("D8～D10", {"清算"}, True),
        }
        self.assertEqual(consensus.impact("D9", {"资金"}, behaviors),
                         ({"退款/B1", "申诉/B3", "通知/B4", "结算/B6"}, {"未知/B5"}))
        self.assertIn("通知/B4", consensus.impact("D9", None, behaviors)[0])
        self.assertIn("通知/B7", consensus.impact("D9", None, behaviors)[1])

    def test_binding_rejects_edits_to_pinned_journal_metadata(self):
        import hashlib

        spec = "| R01 | 主题 | D1 | 退款 |".encode()
        version = hashlib.sha256(spec).hexdigest()
        row = "| D1@r1 | 已确认 | 审计 | 用户要求 | 资金 | - |"
        binding, _ = consensus.bind(spec, version, row)
        with self.assertRaises(ValueError):
            consensus.bind(spec, version, row.replace("已确认", "否决"), previous=binding)
        revised = row + "\n| D1@r2 | 否决 | 审计 | 政策调整 | 支付 | D1@r1 |"
        self.assertEqual(consensus.bind(spec, version, revised, previous=binding),
                         (binding, {"D1"}))
        for old, new in (("已确认", "否决"), ("资金", "通知"), ("用户要求", "推测")):
            with self.subTest(field=old), self.assertRaises(ValueError):
                consensus.bind(spec, version, revised.replace(old, new), previous=binding)

    def test_switch_requires_original_bytes_and_matching_history(self):
        import hashlib

        old = "| D1 | 原文 |".encode()
        spec = "| R01 | 主题 | D1 | 退款 |".encode()
        current = "| D1@r2 | 新文 |\n| D1@r1 → r2 | 原因 | 原文 |"
        hashes = [hashlib.sha256(data).hexdigest() for data in (spec, old)]
        binding, changed = consensus.bind(spec, hashes[0], current, legacy=(old, hashes[1]))
        self.assertEqual(changed, {"D1"})
        self.assertEqual(binding["legacy"], hashes[1])
        self.assertEqual(consensus.bind(spec, hashes[0], current + "\n| D2 | 其他 |",
                                        previous=binding)[0], binding)
        for data, source, draft in ((spec+b" ", old, current), (spec, old+b" ", current),
                                    (spec, old, current.replace("原文", "篡改"))):
            with self.assertRaises(ValueError):
                consensus.bind(data, hashes[0], draft, legacy=(source, hashes[1]))

    def test_lost_receipt_recovers_from_disk_and_trace_ignores_row_order(self):
        from scripts.lib.workspace import snapshot

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            path = root / ".sdd/decision-consensus/pay.md"
            for body in ("原决定", "新决定"):
                items = [("D1", "已确认", body, "用户要求", "支付")]
                consensus.save(root, "pay", "支付", snapshot(path), items, sdd=True)
            # The coordinator stopped before recording the second receipt.
            recovered = snapshot(path)
            for _ in range(2):
                result = consensus.save(root, "pay", "支付", recovered, items, sdd=True)
                self.assertEqual(result[1:3], (recovered, ["D1@r2"]))
            text = path.read_text()
            self.assertEqual(consensus.trace(text, "D1"),
                             consensus.trace("\n".join(reversed(text.splitlines())), "D1"))
