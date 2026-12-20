from datetime import datetime, timezone
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

_AGENT = Path(__file__).resolve().parents[4]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.sdx import decision  # noqa: E402


class DecisionContractTest(unittest.TestCase):
    def adr(self, number, *, library="a", supersedes=()):
        return decision.ADR(number, "topic", "Title", "Accepted", library=library, supersedes=supersedes)

    def test_local_identity(self):
        records = [self.adr(1), self.adr(2), self.adr(1, library="b")]
        groups = decision.distinguish_library(records)
        self.assertEqual([adr.number for adr in groups["a"]], [1, 2])
        self.assertNotEqual(records[0].key, records[2].key)
        self.assertEqual(decision.find_conflicts(records), [(records[0], records[1])])
        with self.assertRaisesRegex(decision.DecisionError, "同库同号"):
            decision.distinguish_library([*records, self.adr(1)])

    def approval(self, subject):
        return decision.Approval(subject, "reviewer", datetime.now(timezone.utc), "explicit confirmation")

    def test_approval(self):
        for current, target in [("Proposed", "Accepted"), ("Accepted", "Superseded")]:
            with self.subTest(target=target):
                adr = decision.ADR(1, "topic", "Title", current, library="lib")
                with self.assertRaisesRegex(decision.DecisionError, "明确批准"):
                    decision.approve_transition(adr, target, content=b"body")
                approval = self.approval(decision.transition_subject(adr, target, content=b"body"))
                self.assertEqual(decision.approve_transition(adr, target, content=b"body", approval=approval), target)
                revised = decision.ADR(1, "topic", "Different", current, library="lib")
                with self.assertRaisesRegex(decision.DecisionError, "明确批准"):
                    decision.approve_transition(revised, target, content=b"body", approval=approval)
                with self.assertRaisesRegex(decision.DecisionError, "明确批准"):
                    decision.approve_transition(adr, target, content=b"changed", approval=approval)

    def test_replacement_graph_is_local_and_acyclic(self):
        with self.assertRaisesRegex(decision.DecisionError, "替代环"):
            decision.validate_supersede_chains([self.adr(1, supersedes=(2,)), self.adr(2, supersedes=(1,))])
        with self.assertRaisesRegex(decision.DecisionError, "替代目标不存在"):
            decision.validate_supersede_chains([self.adr(2, supersedes=(1,)), self.adr(1, library="b")])
        records = [self.adr(2, supersedes=(1,)), self.adr(1), self.adr(1, library="b")]
        self.assertEqual(decision.validate_supersede_chains(records), records)

    def test_rebuild_preserves_numbers_and_blocks_unreadable_sources(self):
        body = "## 状态\n\n- 已通过 (Accepted)\n\n## 决策\n\n- A | B\n"
        with TemporaryDirectory() as directory:
            source = Path(directory)
            context = source / "CONTEXT.md"
            original = "# Original\n\n| 决策编号 | ADR锚点 |\n| --- | --- |\n"
            context.write_text(original, encoding="utf-8")
            (source / "ADR-012-topic.md").write_text(body, encoding="utf-8")
            preview = decision.preview_context(source, library="lib")
            self.assertIn(" | ADR-012 | ", preview)
            self.assertIn(r"A \| B", preview)
            (source / "ADR-003-missing.md").symlink_to(source / "missing")
            with self.assertRaisesRegex(decision.DecisionError, "无法完整读取"):
                decision.preview_context(source, library="lib")
            self.assertEqual(context.read_text(encoding="utf-8"), original)

    def test_rebuild_blocks_duplicate_number_and_invalid_body(self):
        body = "## 状态\n- Proposed\n## 决策\n- A\n"
        with self.assertRaisesRegex(decision.DecisionError, "重号"):
            decision.rebuild_context([("ADR-001-a.md", body), ("ADR-001-b.md", body)])
        with self.assertRaisesRegex(decision.DecisionError, "合法状态"):
            decision.rebuild_context([("ADR-001-a.md", body.replace("Proposed", "Invalid"))])

    def test_preview_rejects_replacement_cycle_and_missing_ledger_entry(self):
        with TemporaryDirectory() as directory:
            source = Path(directory)
            one = source / "ADR-001-a.md"
            two = source / "ADR-002-b.md"
            body = "## 状态\n- Superseded by {}\n## 决策\n- Decision\n"
            one.write_text(body.format("ADR-002"), encoding="utf-8")
            two.write_text(body.format("ADR-001"), encoding="utf-8")
            with self.assertRaisesRegex(decision.DecisionError, "替代环"):
                decision.preview_context(source, library="lib")
            two.write_text("## 状态\n- Accepted\n## 决策\n- Replacement\n", encoding="utf-8")
            (source / "CONTEXT.md").write_text("ADR-003", encoding="utf-8")
            with self.assertRaisesRegex(decision.DecisionError, "台账仍引用缺失"):
                decision.preview_context(source, library="lib")


    def test_context_apply_and_stage_dependency(self):
        body = "## 状态\n- Accepted\n## 决策\n- Decision\n"
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "ADR-012-topic.md"
            path.write_text(body, encoding="utf-8")
            preview = decision.plan_context(root, library="lib")
            ledger = root / "CONTEXT.md"
            with self.assertRaisesRegex(decision.DecisionError, "明确批准"):
                decision.apply_context(preview, approval=self.approval("another subject"))
            self.assertFalse(ledger.exists())
            path.write_text(body + "extra\n", encoding="utf-8")
            with self.assertRaisesRegex(decision.DecisionError, "重新预览"):
                decision.apply_context(preview, approval=self.approval(preview.subject))
            self.assertFalse(ledger.exists())
            preview = decision.plan_context(root, library="lib")
            self.assertIn("+| topic | ADR-012", preview.diff)
            self.assertTrue(decision.apply_context(preview, approval=self.approval(preview.subject)))
            self.assertEqual(ledger.read_text(encoding="utf-8"), preview.rendered)
            decision.require_accepted(root, "ADR-012", library="lib")
            path.write_text(body.replace("Accepted", "Proposed"), encoding="utf-8")
            with self.assertRaisesRegex(decision.DecisionError, "尚未生效"):
                decision.require_accepted(root, "ADR-012", library="lib")
            self.assertEqual(ledger.read_text(encoding="utf-8"), preview.rendered)
            self.assertEqual(sorted(p.name for p in root.iterdir()), ["ADR-012-topic.md", "CONTEXT.md"])

    def test_context_rejects_conflicting_accepted_decisions(self):
        body = "## 状态\n- Accepted\n## 决策\n- Decision\n"
        with self.assertRaisesRegex(decision.DecisionError, "同主题决策冲突"):
            decision.rebuild_context([("ADR-001-a.md", body), ("ADR-002-a.md", body)])


    def test_stage_blocks_only_conflicts_on_its_topic(self):
        body = "## 状态\n- Accepted\n## 决策\n- Decision\n"
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "ADR-012-topic.md").write_text(body, encoding="utf-8")
            preview = decision.plan_context(root, library="lib")
            decision.apply_context(preview, approval=self.approval(preview.subject))
            (root / "ADR-013-other.md").write_text("malformed", encoding="utf-8")
            decision.require_accepted(root, "ADR-012", library="lib")
            (root / "ADR-014-topic.md").write_text(body, encoding="utf-8")
            with self.assertRaisesRegex(decision.DecisionError, "同主题决策冲突"):
                decision.require_accepted(root, "ADR-012", library="lib")
