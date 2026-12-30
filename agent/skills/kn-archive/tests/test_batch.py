"""Exercise public skill commands in an isolated repository."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[2]
FIRST = "[A] 支持原路退款"
NEXT = "[U] 支持部分退款"
LINK = "order.md#refund"
TABLE = ("---\ntitle: 示例\n---\n# 示例\n\n"
         "| 主标题 | 副标题 | 归档业务知识 |\n| --- | --- | --- |\n"
         "| 订单 | [创建](order.md#create) | [A] 创建说明 |\n"
         "| 订单 | [退款](order.md#refund) |  " + FIRST + "  |\n"
         "\n## 备注\n保留\n### 文档关键词\n\x60\x60\x60yaml\nkeywords:\n  - 退款\n\x60\x60\x60\n").replace("\n", "\r\n")


class BatchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.buffer = self.root / "overview.md"
        self.buffer.write_bytes(TABLE.encode())
        self.chapter = self.root / "order.md"
        self.chapter.write_text("# 订单\n## refund\n")
        self.git("init", "-q")
        self.git("config", "user.email", "local@example.org")
        self.git("config", "user.name", "Test")
        self.git("config", "core.autocrlf", "false")
        self.git("add", ".")
        self.git("commit", "-qm", "base")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root)

    def cli(self, action, *args, skill="archive", fail=False):
        script = SKILLS / ("kn-" + skill) / "scripts" / (skill + ".py")
        p = subprocess.run([sys.executable, "-B", script, action, *args], cwd=self.root,
                           text=True, capture_output=True)
        if fail:
            self.assertNotEqual(p.returncode, 0, p.stdout)
            return
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_both_inputs_preserve_originals(self):
        (self.root / "knowledge-links.yaml").write_text(
            "links:\n  - type: child\n    repository: https://example.invalid/app.git\n"
            "    path: app\n    dir: docs\n    name: app-a\n    label: app-a\n")
        for skill, flags in [
            ("extract", ["--sources", "inline:" + NEXT, "--target", LINK]),
            ("distill", ["--doc", ".", "--target-layer", "system", "--source-layer", "application",
                         "--candidate", LINK + "|" + NEXT + "|application|app-a",
                         "--candidate", LINK + "|泄漏|application|other"]),
        ]:
            args = ["--overview", self.buffer, *flags]
            preview = self.cli("preview", *args, skill=skill)
            self.cli("apply", *args, "--approve", preview["approval"], skill=skill)
            self.assertEqual(self.buffer.read_bytes(), TABLE.replace(FIRST, FIRST + "<br>" + NEXT).encode())

    def prepare(self, *items, fail=False, content="# 订单\n## refund\n支持原路退款\n"):
        flags = [arg for item in items for arg in ("--entry", item)]
        return self.cli("prepare", "--root", ".", "--overview", self.buffer.name,
                        "--chapter", self.chapter.name, "--anchor", "refund",
                        "--content", content, "--basis", "check-1",
                        "--authorized", "--governance-pass", *flags, fail=fail)

    def finish(self, plan, *, fail=False, basis="check-1", accepted=True, action="apply"):
        return self.cli(action, "--root", ".", "--plan-id", plan["plan_id"],
                        "--approve", plan["approval"], "--basis", basis,
                        "--authorized", "--governance-pass",
                        *(["--chapter-accepted"] if accepted else []), fail=fail)

    def test_snapshot_excludes_staged_work(self):
        (self.root / "other").write_text("unrelated")
        self.git("add", "other")
        self.buffer.write_bytes(TABLE.replace(FIRST, FIRST + "<br>" + NEXT).encode())
        plan = self.prepare(NEXT)
        self.assertEqual(self.git("show", "--format=", "--name-only"), b"overview.md\n")
        self.assertEqual(self.git("show", "HEAD:overview.md"), self.buffer.read_bytes())
        self.assertEqual(self.git("diff", "--cached", "--name-only"), b"other\n")
        self.assertEqual(self.prepare(NEXT)["start"], plan["start"])

    def test_reuse_and_distinguish_batches(self):
        start = self.git("rev-parse", "HEAD").decode().strip()
        self.buffer.write_bytes(TABLE.replace(FIRST, FIRST + "<br>" + NEXT).encode())
        first = self.prepare(FIRST)
        self.assertEqual(first["start"], start)
        self.assertNotEqual(first["plan_id"], self.prepare(FIRST)["plan_id"])
        self.prepare("[D] 退款", fail=True)

    def test_only_selected_changes_enter_commit(self):
        p = self.prepare(FIRST)
        (self.root / "other").write_text("unrelated")
        self.git("add", "other")
        self.buffer.write_bytes(TABLE.replace(FIRST, FIRST + "<br>" + NEXT).encode())
        self.finish(p, accepted=False, fail=True)
        self.finish(p, basis="changed", fail=True)
        self.assertEqual(self.git("rev-parse", "HEAD").decode().strip(), p["start"])
        self.finish(p)
        self.assertEqual(self.git("show", "HEAD:overview.md"), TABLE.replace(FIRST, "—").encode())
        self.assertEqual(self.buffer.read_bytes(), TABLE.replace(FIRST, NEXT).encode())
        self.assertEqual(self.git("diff", "--cached", "--name-only"), b"other\n")
        self.assertEqual(self.git("show", "--format=", "--name-only"), b"order.md\noverview.md\n")
        for key in ("start", "plan_id"):
            self.assertIn(p[key].encode(), self.git("log", "-1", "--format=%B"))
        self.buffer.write_bytes(TABLE.encode())
        self.finish(p, action="retry-settle", fail=True)
        self.assertEqual(self.buffer.read_bytes(), TABLE.encode())

    def test_retry_only_settles_accepted_originals_at_one_of_three_namesakes(self):
        other = self.root / "other" / "order.md"
        other.parent.mkdir()
        other.write_bytes(self.chapter.read_bytes())
        same = "| 订单 | [退款](other/order.md#refund) | " + FIRST + " |\r\n"
        source = TABLE.replace("[A] 创建说明", FIRST).replace("\r\n## 备注", same + "\r\n## 备注")
        self.buffer.write_bytes(source.encode())
        self.git("add", ".")
        self.git("commit", "-qm", "same title and original across paths and anchors")

        def pending(cell):
            return source.replace("  " + FIRST + "  |", "  " + cell + "  |").encode()

        self.buffer.write_bytes(pending(FIRST + "<br>" + NEXT + "<br>[A] 未选"))
        plan = self.prepare(FIRST, NEXT)
        self.assertEqual(self.git("show", "HEAD:overview.md"), pending(FIRST + "<br>" + NEXT))
        before = self.chapter.read_bytes(), self.buffer.read_bytes()
        self.finish(plan, accepted=False, fail=True)
        self.finish(plan, action="retry-settle", fail=True)
        self.assertEqual((self.chapter.read_bytes(), self.buffer.read_bytes()), before)

        keep = "[U] 改写<br>[A] 未选<br>[D] 冲突待核对<br>[A] 后加"
        self.buffer.write_bytes(pending(FIRST + "<br>" + keep))
        result = self.finish(plan)
        self.assertEqual((result["settled"], result["remaining"]), ([FIRST], [NEXT]))
        self.assertEqual(self.buffer.read_bytes(), pending(keep))
        stamp = self.chapter.stat().st_mtime_ns
        self.buffer.write_bytes(pending(NEXT + "<br>" + keep))
        self.finish(plan, action="retry-settle", accepted=False, fail=True)
        self.assertEqual(self.buffer.read_bytes(), pending(NEXT + "<br>" + keep))
        self.assertEqual(self.finish(plan, action="retry-settle")["settled"], [NEXT])
        self.assertEqual(self.chapter.stat().st_mtime_ns, stamp)
        self.assertEqual(other.read_bytes(), before[0])
        self.assertEqual(self.buffer.read_bytes(), pending(keep))
        self.assertEqual(self.git("show", "HEAD:overview.md"), pending("—"))

    def test_partial_retry_skips_reentered_original(self):
        both = TABLE.replace(FIRST, FIRST + "<br>" + NEXT)
        self.buffer.write_bytes(both.encode())
        p = self.prepare(FIRST, NEXT)
        self.buffer.write_bytes(both.replace(NEXT, NEXT + "<br>" + NEXT).encode())
        result = self.finish(p)
        self.assertEqual(result["remaining"], [NEXT])
        self.assertEqual(self.buffer.read_bytes(), TABLE.replace(FIRST, NEXT + "<br>" + NEXT).encode())
        stamp = self.chapter.stat().st_mtime_ns
        self.buffer.write_bytes(both.encode())
        self.finish(p, action="retry-settle")
        self.assertEqual(self.chapter.stat().st_mtime_ns, stamp)
        self.assertEqual(self.buffer.read_bytes(), TABLE.encode())
        self.assertEqual(self.git("show", "--format=", "--name-only"), b"overview.md\n")

    def test_source_edit_during_commit_stops_before_worktree_replacement(self):
        plan = self.prepare(FIRST)
        before = self.chapter.read_bytes(), self.git("ls-files", "--stage")
        # Simulate another writer after the branch moves, before checkout.
        hooks = self.root / ".git" / "hooks"
        self.git("config", "core.hooksPath", str(hooks))
        hook = hooks / "reference-transaction"
        hook.write_text('#!/bin/sh\nif [ "$1" = committed ]; then\n'
                        '    printf "现场改写\\n" > overview.md\nfi\n')
        hook.chmod(0o755)
        self.finish(plan, fail=True)
        self.assertEqual(self.buffer.read_text(), "现场改写\n")
        self.assertEqual((self.chapter.read_bytes(), self.git("ls-files", "--stage")), before)
        self.finish(plan, action="retry-settle", fail=True)
        self.assertEqual(self.buffer.read_text(), "现场改写\n")

    def test_uncertain_progress_or_changed_original_never_writes(self):
        p = self.prepare(FIRST)
        for changed in (TABLE.replace(FIRST, FIRST + "改写"), TABLE.replace("#refund", "#other"),
                        TABLE.replace(FIRST, FIRST + "<br>" + FIRST)):
            self.buffer.write_bytes(changed.encode())
            self.finish(p, fail=True)
            self.assertEqual(self.buffer.read_bytes(), changed.encode())
        self.buffer.write_bytes(TABLE.encode())
        self.git("commit", "--allow-empty", "-qm", "interruption")
        self.finish(p, fail=True)
        self.assertEqual(self.buffer.read_bytes(), TABLE.encode())

    def test_legacy_keys_cannot_settle(self):
        for key in ("订单", "missing", "order.md#create,missing", LINK):
            self.cli("retry-settle", "--overview", self.buffer, "--keys", key,
                     "--chapter-accepted", fail=True)
            self.assertEqual(self.buffer.read_bytes(), TABLE.encode())

    def test_snapshot_projects_new_row_and_existing_cell(self):
        for link in ("order.md#refund", "order.md#return"):
            if link == LINK:
                disk = TABLE.replace(FIRST, FIRST + "<br>" + NEXT + "<br>[A] 未选")
                expected = TABLE.replace(FIRST, FIRST + "<br>" + NEXT)
            else:
                self.chapter.write_text("# 订单\n## refund\n## return\n")
                self.git("add", "order.md")
                self.git("commit", "-qm", "other heading")
                base = self.git("show", "HEAD:overview.md").decode()
                row = "| 订单 | [退货](order.md#return) | " + NEXT + " |\r\n"
                expected = base.replace("\r\n## 备注", row + "\r\n## 备注")
                disk = expected.replace(NEXT + " |\r\n\r\n", NEXT + "<br>[A] 未选 |\r\n\r\n")
            disk = disk.replace("创建说明", "改写").replace("保留", "私有备注")
            self.buffer.write_bytes(disk.encode())
            self.cli("prepare", "--root", ".", "--overview", self.buffer.name,
                     "--chapter", self.chapter.name, "--anchor", link.split("#")[1],
                     "--content", self.chapter.read_text(), "--basis", "check",
                     "--authorized", "--governance-pass", "--entry", NEXT)
            self.assertEqual(self.git("show", "HEAD:overview.md"), expected.encode())
            self.assertEqual(self.buffer.read_bytes(), disk.encode())

    def test_git_operation_blocks_snapshot(self):
        (self.root / ".git" / "MERGE_HEAD").write_bytes(self.git("rev-parse", "HEAD"))
        self.prepare(FIRST, fail=True)

    def test_nested_library_snapshot_does_not_copy_unselected_items(self):
        self.root = self.root / "docs"
        self.root.mkdir()
        self.buffer = self.root / "overview.md"
        self.chapter = self.root / "order.md"
        self.chapter.write_text("# 订单\n## refund\n")
        self.git("add", "order.md")
        self.git("commit", "-qm", "nested")
        self.buffer.write_bytes(TABLE.encode())
        p = self.prepare(FIRST)
        self.assertEqual(self.git("show", "--format=", "--name-only"), b"docs/overview.md\n")
        self.assertNotIn("创建说明".encode(), self.git("show", "HEAD:docs/overview.md"))
        self.finish(p)
        self.assertEqual(self.buffer.read_bytes(), TABLE.replace(FIRST, "—").encode())

    def test_rebase_blocks_completion(self):
        p = self.prepare(FIRST)
        (self.root / ".git" / "rebase-merge").mkdir()
        self.finish(p, fail=True)
        self.assertEqual(self.buffer.read_bytes(), TABLE.encode())

    def test_competing_plan_and_unknown_checkpoint_cannot_replay(self):
        a, b = self.prepare(FIRST), self.prepare(FIRST)
        self.finish(a)
        self.buffer.write_bytes(TABLE.encode())
        self.finish(b, fail=True)
        self.assertEqual(self.buffer.read_bytes(), TABLE.encode())
        c = self.prepare(FIRST)
        progress = self.root / ".git" / ".handoff-plans" / (c["plan_id"] + ".progress")
        progress.write_text(json.dumps({"head": c["start"], "done": ["unknown"]}))
        self.finish(c, fail=True)
        self.assertEqual(self.buffer.read_bytes(), TABLE.encode())

    def test_no_changes_outside_accepted_section(self):
        self.chapter.write_text("# 订单\n## refund\n## other\n保留\n")
        self.git("add", "order.md")
        self.git("commit", "-qm", "sibling")
        self.prepare(FIRST, fail=True)

    def test_markdown_section_boundaries(self):
        for heading in (" ## other ###", "  # other", "   ## other", "other\n---",
                        "other\n===", "##", "## refund ###", "~~~\n## fake"):
            with self.subTest(heading=heading):
                source = "# 订单\n## refund\n原文\n\n" + heading + "\n保留\n"
                self.chapter.write_text(source)
                self.git("commit", "-qam", "boundary")
                self.prepare(FIRST, content=source.replace("保留", "越界"), fail=True)

    def test_real_target_excludes_code_examples(self):
        for target in ("   ## refund ###", "refund\n---"):
            with self.subTest(target=target):
                source = ("# 订单\n~~~~\n## refund\n~~~\n~~~~\n\n    ## refund\n\n"
                          + target + "\n原文\n\n其他\n---\n保留\n")
                self.chapter.write_text(source)
                self.git("commit", "-qam", "real target")
                self.prepare(FIRST, content=source.replace("原文", "更新"))

    def test_model_rejection_preserves_head_index_and_worktree(self):
        metadata = "---\nontology:\n  model_version: definitions-1\n---\n"
        (self.root / "other").write_text("staged")
        self.git("add", "other")

        def state():
            return (self.git("rev-parse", "HEAD"), self.git("ls-files", "--stage"),
                    {p.name: p.read_bytes() for p in self.root.iterdir() if p.is_file()})

        plan = self.prepare(FIRST)
        self.buffer.write_bytes(TABLE.replace("title: 示例", "ontology:\r\n  model_version: definitions-1").encode())
        before = state()
        self.finish(plan, fail=True)
        self.assertEqual(state(), before)

    def test_incompatible_chapter_blocks_snapshot_and_reuse(self):
        metadata = "---\nontology:\n  model_version: definitions-1\n---\n"
        source = metadata + self.chapter.read_text()
        self.chapter.write_text(source)
        self.git("commit", "-qm", "model", "--", self.chapter.name)
        self.buffer.write_bytes(TABLE.replace(FIRST, NEXT).encode())
        before = self.git("rev-parse", "HEAD"), self.git("ls-files", "--stage")
        for item in (NEXT, FIRST):
            with self.subTest(item=item):
                self.buffer.write_bytes(TABLE.replace(FIRST, item).encode())
                self.prepare(item, content=source + "新正文\n", fail=True)
                self.assertEqual((self.git("rev-parse", "HEAD"), self.git("ls-files", "--stage")), before)
                self.assertEqual(self.chapter.read_bytes(), source.encode())
                self.assertEqual(self.buffer.read_bytes(), TABLE.replace(FIRST, item).encode())
