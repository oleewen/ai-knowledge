import json
import os
import subprocess
import sys
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

from delivery import test_acceptance
from tickets.test_tickets import CLI


class Archive(unittest.TestCase):
    ticket = test_acceptance.Acceptance.ticket
    record = test_acceptance.Acceptance.record
    write = test_acceptance.Acceptance.write
    snapshot = test_acceptance.Acceptance.snapshot

    def setUp(self):
        test_acceptance.Acceptance.setUp(self)
        self.path, self.evidence = self.record("01")
        self.target = self.root / "archive" / self.feature.name
        env = patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(self.context))
        env.start()
        self.addCleanup(env.stop)

    def archive(self, *flags, fail=False):
        before = self.snapshot()
        result = subprocess.run([sys.executable, "-B", CLI, "archive", self.feature,
                                 "--root", self.root, *flags], capture_output=True, text=True)
        self.assertEqual(result.returncode, int(fail), result.stderr + result.stdout)
        data = json.loads(result.stdout)
        self.assertEqual(data["ok"], not fail)
        if fail or "--apply" not in flags:
            self.assertEqual(before, self.snapshot())
        return data

    def test_checklist_preflight_is_read_only(self):
        from shutil import copytree
        from scripts.lib.archive import preflight_checklist
        from scripts.lib.ownership import locked

        sources = [self.feature] + [copytree(self.feature, self.root / f"spec-{n}") for n in range(2, 5)]
        items = [(src, self.root / "archive" / src.name, self.context) for src in sources]
        retained = self.root / "retained"
        retained.mkdir()
        (retained / "proof").write_text("unique")
        before = self.snapshot()
        results = preflight_checklist(items)
        self.assertEqual(json.loads(json.dumps(results)), results)
        self.assertEqual([row["state"] for row in results], ["completed"] * 4)
        self.assertEqual([row["target"] for row in results], [str(dst) for _, dst, _ in items])
        self.assertFalse(self.target.parent.exists())
        with locked(sources[3]), self.assertRaisesRegex(ValueError, "正在写入.*spec-4"):
            preflight_checklist(items)
        conflict = items[2][1]
        conflict.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "归档目标冲突.*spec-3"):
            preflight_checklist(items)
        self.assertEqual(list(conflict.parent.iterdir()), [conflict])
        self.assertTrue(all(src.is_dir() for src in sources))
        self.assertEqual(before, self.snapshot())

    def test_checklist_preflight_requires_current_evidence(self):
        from scripts.lib.archive import preflight_checklist

        before = self.snapshot()
        for context in (None, dict(self.context, version="later"), dict(self.context, published_issues=[])):
            with self.subTest(context=context), self.assertRaisesRegex(ValueError, "spec-demo"):
                preflight_checklist([(self.feature, self.target, context)])
        with self.assertRaisesRegex(ValueError, "清单路径"):
            preflight_checklist([(self.feature, self.target.parent / "other", self.context)])
        self.assertEqual(before, self.snapshot())

        def changed_during_preview():
            yield self.feature, self.target, self.context
            (self.feature / "proof").write_text("late evidence")

        with self.assertRaisesRegex(ValueError, "spec-demo"):
            preflight_checklist(changed_during_preview())
        self.assertFalse(self.target.parent.exists())

    def test_consensus_cannot_be_archived_with_an_explicit_root(self):
        self.root = self.root / "consensus"
        self.root.mkdir()
        self.feature = self.feature.rename(self.root / self.feature.name)
        self.archive("--dry-run", fail=True)
        self.archive("--apply", fail=True)

    def test_publication_required_only_for_whole_feature(self):
        from scripts.api import acceptance_errors

        local = self.context.copy()
        local.pop("published_issues", None)
        self.assertFalse(acceptance_errors(self.feature, "01", context=local, final=True))
        for changes in ({}, {"published_issues": ["01", "02"]}, {"published_issues": ["01", "01"]}):
            with self.subTest(changes=changes):
                context = dict(local, **changes)
                self.assertTrue(acceptance_errors(self.feature, context=context))
                with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(context)):
                    self.archive("--dry-run", fail=True)
                    self.archive("--apply", fail=True)
                    self.assertFalse(self.target.exists())

    def test_closed_stderr_and_unavailable_timing_preserve_archive_result(self):
        import io
        from contextlib import redirect_stderr, redirect_stdout
        from scripts.lib.cli import main

        args = ["archive", str(self.feature), "--root", str(self.root), "--apply"]
        closed = io.StringIO()
        closed.close()
        with patch.dict(os.environ, SDD_TIMING_DB=str(self.root)), redirect_stderr(closed):
            with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT="{}"):
                for stream in (closed, None):
                    with redirect_stderr(stream), redirect_stdout(io.StringIO()) as out:
                        self.assertEqual(main(args), 1)
                        self.assertFalse(json.loads(out.getvalue())["ok"])
                        self.assertTrue(self.feature.exists())
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(args), 0)
                self.assertEqual(json.loads(out.getvalue())["state"], "archived")

    def test_nested_fence_does_not_hide_following_link(self):
        decision = self.feature / "decision.md"
        example = "- > ~~~md\n  > [r]: missing.md\n  > ~~~\n"
        decision.write_text(example)
        self.archive("--dry-run")
        decision.write_text(example + "[real](missing.md)\n")
        self.archive("--dry-run", fail=True)

    def test_preflight_requires_current_acceptance_and_is_read_only(self):
        self.assertEqual(self.archive()["state"], "completed")
        self.assertFalse(self.target.parent.exists())
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT="{}"):
            self.archive("--apply", fail=True)
        self.ticket("01", status="claimed")
        self.archive(fail=True)

    invoke = test_acceptance.Acceptance.invoke
    call = test_acceptance.Acceptance.call

    def test_dispatch_to_delivery_summary_survives_archive(self):
        from scripts.api import resolve_feature

        consensus = self.root / "consensus" / "demo.md"
        consensus.parent.mkdir()
        consensus.write_bytes(b"shared")
        self.assertEqual(resolve_feature(self.root, root=self.root), self.feature)
        self.token = ""
        cache = TemporaryDirectory()
        self.addCleanup(cache.cleanup)
        with patch.dict(os.environ, SDD_TIMING_DB=os.path.join(cache.name, "run.db"),
                        SDD_TIMING_RUN="demo", SDD_TIMING_EVENT="dispatch"):
            self.token = self.call("acquire", self.feature, "--workspace", self.root, "--run", "r")["token"]
            self.call("release", self.feature)
            with patch.dict(os.environ, SDD_TIMING_EVENT="precheck", SDD_ACCEPTANCE_CONTEXT="{}"):
                for _ in range(2):
                    self.archive("--apply", fail=True)
            with patch.dict(os.environ, SDD_TIMING_EVENT="verified"):
                self.archive("--apply")
            output = subprocess.check_output([sys.executable, "-B", CLI, "timing", "summary",
                                              self.feature, "--full"])
        events = json.loads(output)["events"]
        self.assertEqual([(e["stage"], e["result"]) for e in events], [
            ("dispatch", "ok"), ("dispatch", "ok"), ("delivery", "failed"), ("delivery", "ok")])
        self.assertEqual(consensus.read_bytes(), b"shared")
        with self.assertRaises(ValueError):
            resolve_feature(self.root, root=self.root)

    def test_dispatch_and_concurrent_writer_block_archive(self):
        from scripts.lib.ownership import locked
        self.token = ""
        self.token = self.call("acquire", self.feature, "--workspace", self.root, "--run", "r")["token"]
        self.archive(fail=True)
        self.archive("--apply", fail=True)
        self.call("release", self.feature)
        with locked(self.feature):
            self.archive("--apply", fail=True)
        self.archive("--dry-run")

    def test_archive_preserves_materials_and_linked_followup(self):
        (self.feature / "execution.yaml").write_text("base: {format_version: 1}")
        (self.feature / "scratch").write_text("temporary")
        (self.feature / "decision.md").write_text("[spec](spec.md)")
        before = {self.target / p.relative_to(self.feature): v for p, v in self.snapshot().items()}
        self.archive()
        self.assertEqual(self.archive("--apply")["state"], "archived")
        self.assertFalse(self.feature.exists())
        self.assertEqual(before, self.snapshot())
        followup = self.root / "spec-fix"
        followup.mkdir()
        (followup / "spec.md").write_text(f"[history]({self.target}/spec.md)")
        self.feature = followup
        self.issues = followup / "issues"
        self.issues.mkdir()
        self.record("01")
        self.archive("--apply")
        self.assertTrue(before.items() <= self.snapshot().items())

    def test_archive_refuses_unversioned_recovery_records(self):
        (self.feature / "execution.yaml").write_text("base: abc")
        self.archive("--apply", fail=True)
        self.assertFalse(self.target.exists())

    def test_existing_empty_target_is_never_replaced(self):
        self.archive()
        self.target.mkdir(parents=True)
        original = self.target.stat().st_ino
        self.archive("--apply", fail=True)
        self.archive(fail=True)
        self.assertEqual(original, self.target.stat().st_ino)

    def test_relocated_reference_definition_blocks_preflight_and_apply(self):
        (self.root / "ref.md").write_text("# Notes")
        (self.feature / "decision.md").write_text("[link][r]\n\n[r]: ../ref.md\n")
        for flags in ((), ("--apply",)):
            with self.subTest(flags=flags):
                self.archive(*flags, fail=True)

    def test_link_after_list_fence_is_real(self):
        (self.root / "ref.md").write_text("# Reference")
        (self.feature / "decision.md").write_text(
            "100. ~~~md\n     示例\n     ~~~\n\n     [真实引用](../ref.md)\n")
        self.archive("--dry-run", fail=True)
        self.archive("--apply", fail=True)

    def test_indented_paragraph_link_blocks_archive(self):
        (self.root / "ref.md").write_text("# Notes")
        (self.feature / "decision.md").write_text("正文\n    [real](../ref.md)")
        for flags in ((), ("--apply",)):
            with self.subTest(flags=flags):
                self.archive(*flags, fail=True)

    def test_continuous_paragraph_links_at_same_quote_depth_block_archive(self):
        (self.root / "ref.md").write_text("# Notes")
        for prefix in ("", "> ", "> > "):
            text = f"{prefix}正文\n{prefix}续行\n{prefix}    [real](../ref.md)"
            (self.feature / "decision.md").write_text(text)
            for flags in ((), ("--apply",)):
                with self.subTest(prefix=prefix, flags=flags):
                    self.archive(*flags, fail=True)

    def test_literal_backticks_leave_links_visible(self):
        (self.root / "ref.md").write_text("# Notes")
        for text in (
            r"\`[real](../ref.md)\`",
            r"\\\`[real](../ref.md)\`",
            r"\``[real](../ref.md)``",
            "``[real](../ref.md)`",
        ):
            (self.feature / "decision.md").write_text(text)
            for flags in ((), ("--apply",)):
                with self.subTest(text=text, flags=flags):
                    self.archive(*flags, fail=True)

    def test_code_examples_survive_archive(self):
        (self.root / "ref.md").write_text("# Notes")
        examples = (
            "正文\n>     [demo](../ref.md)\n",
            "> 正文\n    [demo](../ref.md)\n",
            "> 正文\n> >     [demo](../ref.md)\n",
            "> > 正文\n>     [demo](../ref.md)\n",
            "正文\n>     示例\n    [demo](../ref.md)\n",
            r"\\`[demo](../ref.md)`" + "\n",
            r"\``[demo](../ref.md)\`" + "\n",
            "``a ` [demo](../ref.md) ` b``\n",
            "    [r]: ../ref.md\n",
            "> ```md\n> [r]: ../ref.md\n> ```\n",
            "> ```[demo](../ref.md)```\n",
            "Text `[demo](../ref.md)`\n",
        )
        decision = self.feature / "decision.md"
        for example in examples:
            with self.subTest(example=example):
                decision.write_text(example)
                self.archive()
        decision.write_text("\n".join(examples))
        self.archive("--apply")
        self.assertEqual((self.target / decision.name).read_text(), "\n".join(examples))

    def test_container_definitions_cannot_bypass_archive_checks(self):
        (self.root / "ref.md").write_text("# Notes")
        for flags in ((), ("--apply",)):
            for definition in (
                "> [r]: ../ref.md",
                "> - ```md\n>   example\n> [r]: ../ref.md",
                "> ```md\n> example\n[r]: ../ref.md",
                "```example```\n\n[r]: ../ref.md",
                "> `example` [real](../ref.md)",
                "- [r]: ../ref.md",
                "1) > - [r]:\n   >   <../ref.md>",
                "- item\n\n      [r]: ../ref.md",
                "> [long\n> label]:\n> ../ref.md",
                "> [r]:\n> <unterminated",
            ):
                with self.subTest(flags=flags, definition=definition):
                    label = "long label" if "long" in definition else "r"
                    (self.feature / "decision.md").write_text(f"[link][{label}]\n\n{definition}\n")
                    self.archive(*flags, fail=True)

    def test_reference_anchors_survive_move_and_examples_are_ignored(self):
        (self.feature / "ref.md").write_text("# Notes")
        docs = self.feature / "docs"
        docs.mkdir()
        (docs / "decision.md").write_text(
            '# Local\n[link][r] [here][] [web]\n\n'
            '[r]: <../ref.md#notes> "Notes"\n[here]: #local\n[web]: https://example.org\n\n'
            '```md\n[demo][r]\n\n[r]: ../../missing.md\n```\n'
        )
        self.archive()
        self.archive("--apply")

    def test_missing_and_relocated_references_block_move(self):
        decision = self.feature / "decision.md"
        decision.write_text("[log](evidence/missing.txt)")
        self.archive(fail=True)
        (self.root / "log").write_text("baseline")
        decision.write_text("[log](../log)")
        self.archive("--apply", fail=True)
        decision.write_text("[log](spec.md)")
        self.archive("--apply")

    def test_concurrent_archive_rechecks_final_evidence(self):
        from scripts.api import requirements_digest
        self.record("02")
        os.environ["SDD_ACCEPTANCE_CONTEXT"] = json.dumps(self.context)
        self.archive("--apply", fail=True)
        proof = self.feature / "evidence/log"
        proof.parent.mkdir()
        digest = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        self.write(proof.parent / "acceptance.md", dict(
            self.evidence, requirements=requirements_digest(self.feature),
            results=["01 integrated", "02 integrated"], references={"evidence/log": digest}))
        proof.write_text("abc")
        self.archive()
        proof.write_text("changed")
        self.archive("--apply", fail=True)
        proof.write_text("abc")
        self.token = ""
        self.call("archive", self.feature, "--root", self.root, "--apply", race=True)
        self.assertEqual((self.target / "evidence/log").read_text(), "abc")
        self.call("acquire", self.target, "--workspace", self.root, "--run", "r", fail=True)
