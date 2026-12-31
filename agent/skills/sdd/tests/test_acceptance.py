import json
import os
import sys
import unittest
from unittest.mock import patch

from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_tickets
import test_ownership

sys.path.insert(0, str(test_tickets.CLI.parents[1]))


class Acceptance(unittest.TestCase):
    setUp = test_tickets.Tickets.setUp
    ticket = test_tickets.Tickets.ticket
    snapshot = test_tickets.Tickets.snapshot
    command = test_tickets.Tickets.command

    def acquire(self):
        self.token = ""
        self.token = self.call("acquire", self.feature, "--workspace", self.root, "--run", "r")["token"]

    def move(self, path, previous, target, fail=False):
        import hashlib
        return self.call("update", self.feature, path.stem.split("-")[0], "--worker", "w",
                         "--from", previous, "--to", target, "--reason", "边界调整",
                         "--mtime-ns", str(path.stat().st_mtime_ns),
                         "--sha256", hashlib.sha256(path.read_bytes()).hexdigest(), fail=fail)

    def test_evidence_examples_and_business_boundary(self):
        from scripts.lib.acceptance import acceptance_errors, requirements_digest
        path, record = self.record("01")
        downstream, _ = self.record("02", ["01"])
        self.record("03")
        text = path.read_text() + "\n运行记录\n~~~~md\n## Decisions\n```yaml\n{}\n```\n~~~~\n"
        path.write_bytes(text.replace("\n", "\r\n").encode())
        self.assertEqual(requirements_digest(self.feature, "01"), record["requirements"])

        def errors(key):
            return acceptance_errors(self.feature, key, context=self.context)

        self.assertFalse(errors("01"))
        self.assertFalse(errors("02"))
        path.write_text(text.replace("[x]", "[ ]"))
        self.assertEqual(requirements_digest(self.feature, "01"), record["requirements"])
        self.assertTrue(errors("01"))
        for wording in ("超过", "达到"):
            path.write_text(text.replace("Works", wording + " 24 小时通知"))
            self.assertTrue(errors("01"))
            self.assertTrue(errors("02"))
            self.assertFalse(errors("03"))
            if wording == "超过":
                self.write(path, dict(record, requirements=requirements_digest(self.feature, "01")))
                self.write(downstream, dict(record, requirements=requirements_digest(self.feature, "02")))
                self.assertFalse(errors("02"))

    def test_chain_snapshot(self):
        from argparse import Namespace
        from collections import Counter
        from scripts.lib.cli import read
        from scripts.lib.tickets import parse_ticket
        from scripts.lib.acceptance import requirements_digest
        deps = []
        for number in range(1, 13):
            key = f"{number:02}"
            _, record = self.record(key, deps)
            deps = [key]
        report = self.feature / "evidence/acceptance.md"
        report.parent.mkdir()
        self.write(report, dict(record, requirements=requirements_digest(self.feature),
                                format_version=1, results={f"{i:02}": "passed" for i in range(1, 13)}))
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(self.context)):
            reads = Counter()
            original = Path.read_bytes

            def count(path):
                if path.parent == self.issues:
                    reads[path.name] += 1
                return original(path)

            with (patch.object(Path, "read_bytes", count),
                  patch("scripts.lib.tickets.parse_ticket", wraps=parse_ticket) as parse):
                result = read(Namespace(root=self.root, feature=self.feature))
            self.assertEqual(result["state"], "completed")
            self.assertEqual(dict(reads), {p.name: 1 for p in self.issues.iterdir()})
            self.assertEqual(Counter(call.args[0] for call in parse.call_args_list),
                             Counter(self.issues.iterdir()))
            self.assertEqual(result, self.command("check"))
            self.assertEqual(result, self.command("status"))

    def test_change_during_claim(self):
        path = self.ticket("01")
        path.write_text(path.read_text().replace("Works", "超过 24 小时通知一次"))
        self.acquire()
        self.call("claim", self.feature, "01", "--worker", "w", "--base", "abc",
                  *test_ownership.version(path))
        original = path.read_text()
        path.write_text(original.replace("超过", "达到"))
        before = self.snapshot()
        self.move(path, "claimed", "implemented", fail=True)
        self.assertEqual(before, self.snapshot())
        path.write_text(original.replace("[ ]", "[x]") + "\n## Evidence\n实测记录\n")
        self.move(path, "claimed", "implemented")

    def test_dependency_change_after_claim(self):
        from scripts.lib.acceptance import requirements_digest
        upstream, record = self.record("01")
        self.record("02", ["01"])
        path = self.ticket("03", ["02"])
        self.acquire()
        self.call("claim", self.feature, "03", "--worker", "w", "--base", "abc",
                  *test_ownership.version(path))
        original = requirements_digest(self.feature, "03")
        self.ticket("04")
        self.write(upstream, dict(record, inputs="new sample"))
        self.assertEqual(original, requirements_digest(self.feature, "03"))
        upstream.write_text(upstream.read_text() + "## Decisions\n达到 24 小时\n")
        self.assertNotEqual(original, requirements_digest(self.feature, "03"))
        self.move(path, "claimed", "implemented", fail=True)

    def test_change_reopen_requires_scoped_review(self):
        from scripts.lib.acceptance import requirements_digest
        upstream, first = self.record("01")
        downstream, second = self.record("02", ["01"])
        self.ticket("03", ["02"])
        self.record("04")
        self.ticket("05", ["04"])
        self.acquire()
        self.move(upstream, "resolved", "pending")
        self.call("claim", self.feature, "01", "--worker", "w", "--base", "abc",
                  *test_ownership.version(upstream))
        current = requirements_digest(self.feature, "01")
        self.assertNotEqual(first["requirements"], current)
        self.write(upstream, dict(first, requirements=current))
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(self.context)):
            self.move(upstream, "claimed", "resolved")
        self.assertEqual(self.command()["ready"], ["05"])
        digest = requirements_digest(self.feature, "02")
        original = downstream.read_text()
        notified = set()
        counts = []
        for seconds in (86399, 86400, 86400):
            if seconds >= 86400:
                notified.add("订单 1")
            counts.append(len(notified))
        self.assertEqual(counts, [0, 1, 1])
        for action, reason, expected in [
                ("unaffected", "", ["05"]), ("rework", "接口变化", ["05"]),
                ("reverify", "边界失效", ["03", "05"]), ("unaffected", "无时间依赖", ["03", "05"])]:
            with self.subTest(action=action, reason=reason):
                review = dict(action=action, reason=reason, requirements=digest)
                downstream.write_text(original.replace("type: task", "type: task\nimpact: " + json.dumps(review)))
                self.assertEqual(self.command()["ready"], ["05"])
                self.write(downstream, dict(second, requirements=digest,
                                            results=[f"86399, 86400, 86400 秒累计通知 {counts}"]
                                            if action == "reverify" else second["results"]))
                self.assertEqual(self.command()["ready"], expected)
                downstream.write_text(original)
                self.write(downstream, dict(second, requirements=digest, impact=review))
                self.assertEqual(self.command()["ready"], expected)

        self.move(downstream, "resolved", "pending")
        self.call("claim", self.feature, "02", "--worker", "w", "--base", "abc",
                  *test_ownership.version(downstream))
        digest = requirements_digest(self.feature, "02")
        impact = dict(action="rework", requirements=digest, reason="重新实现延误判断")
        self.write(downstream, dict(second, requirements=digest, impact=impact, results=["重做后边界通过"]))
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(self.context)):
            self.move(downstream, "claimed", "resolved")
        self.assertEqual(self.command()["ready"], ["03", "05"])

    def test_change_invalid_ancestor_evidence_blocks_return(self):
        upstream, first = self.record("01")
        self.record("02", ["01"])
        path = self.ticket("03", ["02"])
        self.acquire()
        self.call("claim", self.feature, "03", "--worker", "w", "--base", "abc",
                  *test_ownership.version(path))
        self.write(upstream, dict(first, verdict="fail"))
        self.move(path, "claimed", "implemented", fail=True)
        self.write(upstream, first)
        self.move(path, "claimed", "implemented")

    def test_final_digest_uses_only_tickets(self):
        from scripts.lib.acceptance import requirements_digest
        import hashlib
        self.ticket("01")
        material = {"01-demo.md": [
            "task", [], "# Example\n\n## Outcome\nShip\n\n## Acceptance Criteria\n- [] Works", ""]}
        expected = hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest()
        self.assertEqual(requirements_digest(self.feature), expected)

    def test_change_invalid_impact_is_reported(self):
        self.ticket("01", extra="impact: {action: reverify, reason: 2026-12-26}")
        self.assertIn("impact", self.command(code=1)["errors"][0]["message"])

    def test_progress(self):
        self.assertEqual(self.command()["state"], "draft")
        self.ticket("01")
        self.assertEqual(self.command()["state"], "ready")
        self.ticket("01", status="blocked", extra="reason: X\nunblock_when: Y")
        self.assertEqual(self.command()["state"], "blocked")
        self.ticket("02")
        result = self.command()
        self.assertEqual(result["state"], "implementing")
        self.assertIn("01", result["blocked"])
        self.ticket("01", status="resolved")
        self.ticket("02", status="resolved")
        self.assertEqual(self.command()["state"], "verifying")
        archive = self.root / "archive"
        archive.mkdir()
        self.feature = self.feature.rename(archive / self.feature.name)
        self.assertEqual(self.command()["state"], "archived")

    record = test_tickets.Tickets.record
    write = test_tickets.Tickets.write

    invoke = test_ownership.Ownership.invoke
    call = test_ownership.Ownership.call

    def test_resolve_claimed(self):
        self.resolve_with_evidence(False)

    def test_resolve_implemented(self):
        self.resolve_with_evidence(True)

    def resolve_with_evidence(self, implemented):
        path, _ = self.record("01")
        path.write_text(path.read_text().replace("status: resolved", "status: pending"))
        self.token = ""
        self.token = self.call("acquire", self.feature, "--workspace", self.root, "--run", "r")["token"]
        rev = self.call("claim", self.feature, "01", "--worker", "w", "--base", "abc",
                        *test_ownership.version(path))

        def update(target, fail=False):
            return self.call("update", self.feature, "01", "--worker", "w",
                             "--from", rev["status"], "--to", target,
                             "--mtime-ns", rev["mtime_ns"], "--sha256", rev["sha256"], fail=fail)

        if implemented:
            rev = update("implemented")
        before = self.snapshot()
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT="{}"):
            update("resolved", fail=True)
        self.assertEqual(self.snapshot(), before)
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(self.context)):
            self.assertEqual(update("resolved")["status"], "resolved")
            self.assertEqual(self.command()["state"], "completed")
            self.call("release", self.feature)

    def test_changed_predecessor_blocks_claim(self):
        path, _ = self.record("01")
        target = self.ticket("02", ["01"])
        self.token = ""
        self.token = self.call("acquire", self.feature, "--workspace", self.root, "--run", "r")["token"]
        claim = ("claim", self.feature, "02", "--worker", "w", "--base", "abc",
                 *test_ownership.version(target))
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(self.context)):
            original = path.read_text()
            self.assertEqual(self.command()["ready"], ["02"])
            path.write_text(original.replace("Works", "Changed"))
            status = self.command()
            with self.subTest("status"):
                self.assertEqual(status["ready"], [])
                self.assertEqual(status["waiting"], {"02": ["01"]})
            self.call(*claim, fail=True)
            path.write_text(original)
            self.assertEqual(self.call(*claim)["status"], "claimed")

    def test_fenced_output_is_part_of_requirements(self):
        from scripts.lib.acceptance import requirements_digest
        path, record = self.record("01")
        path.write_text(path.read_text().replace("Ship", "Ship\n```text\n- [ ] item\n```"))
        self.write(path, dict(record, requirements=requirements_digest(self.feature, "01")))
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(self.context)):
            self.assertEqual(self.command()["state"], "completed")
            path.write_text(path.read_text().replace("[ ] item", "[x] item"))
            self.assertEqual(self.command()["state"], "verifying")

    def test_inline(self):
        path, record = self.record("01")
        for field in self.context:
            with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(
                    dict(self.context, **{field: "changed"}))):
                self.assertEqual(self.command()["state"], "verifying")
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(self.context)):
            self.assertEqual(self.command()["state"], "completed")
            original = path.read_text()
            for old, new in [("[x]", "[ ]"), ("Works", "Changed"), ("[x] Works", "[x] Works\n- [x] More")]:
                path.write_text(original.replace(old, new))
                self.assertEqual(self.command()["state"], "verifying")

    def test_unified_report(self):
        from scripts.lib.acceptance import acceptance_errors, requirements_digest
        path, first = self.record("01")
        self.record("02")
        report = self.feature / "evidence/acceptance.md"
        report.parent.mkdir()
        report.touch()
        with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(self.context)):
            self.assertEqual(self.command()["state"], "verifying")
            final = dict(first, requirements=requirements_digest(self.feature),
                         results=["01 integrated", "02 integrated"])
            self.write(report, final)
            self.assertEqual(self.command()["state"], "completed")
            for name in ("spec.md", "plan.md"):
                (self.feature / name).write_text("# Revised background")
                self.assertEqual(self.command()["state"], "completed")
            self.write(path, dict(first, results=[]))
            self.assertTrue(acceptance_errors(self.feature, "01"))
            self.assertEqual(self.command()["state"], "verifying")

    def test_failures(self):
        from scripts.lib.acceptance import acceptance_errors
        path, record = self.record("01")
        record["baseline"] = {"old": "outside"}
        for case, impact in [("new", "outside"), ("old", "inside"), ("old", "unknown")]:
            self.write(path, dict(record, failures={case: impact}))
            self.assertTrue(acceptance_errors(self.feature, "01", context=self.context))
        record["failures"] = {"rename": "inside"}
        record["exceptions"] = {"rename": {"scope": "migration"}}
        self.write(path, record)
        self.assertTrue(acceptance_errors(self.feature, context=self.context))
        record["exceptions"]["rename"]["authorization"] = "user decision 4"
        self.write(path, record)
        self.assertFalse(acceptance_errors(self.feature, context=self.context))

    def test_external_proof(self):
        from scripts.lib.acceptance import acceptance_errors
        path, record = self.record("01")
        proof = self.feature / "evidence/rename.txt"
        proof.parent.mkdir()
        proof.write_text("abc")
        digest = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        self.write(path, dict(record, references={"evidence/rename.txt": digest}))
        self.assertFalse(acceptance_errors(self.feature, context=self.context))
        proof.write_text("edited")
        self.assertTrue(acceptance_errors(self.feature, context=self.context))
        self.write(path, dict(record, references={"evidence/../spec.md": digest}))
        self.assertTrue(acceptance_errors(self.feature, context=self.context))

    def test_failed_ticket_cannot_be_hidden_by_final_pass(self):
        from scripts.lib.acceptance import acceptance_errors, requirements_digest
        path, first = self.record("01")
        self.record("02")
        self.write(path, dict(first, verdict="fail"))
        report = self.feature / "evidence/acceptance.md"
        report.parent.mkdir()
        self.write(report, dict(first, requirements=requirements_digest(self.feature),
                                results=["01", "02"]))
        self.assertTrue(acceptance_errors(self.feature, context=self.context))

    def test_later_decision_invalidates_evidence(self):
        from scripts.lib.acceptance import acceptance_errors
        path, _ = self.record("01")
        path.write_text(path.read_text() + "\n## Decisions\nReject empty inventory\n")
        self.assertTrue(acceptance_errors(self.feature, context=self.context))

    def test_failed_review_blocks_resolution(self):
        from scripts.lib.acceptance import acceptance_errors
        path, record = self.record("01")
        self.write(path, dict(record, behavior="fail"))
        self.assertTrue(acceptance_errors(self.feature, "01", context=self.context))

    def test_versioned_minimum_and_exceptions(self):
        from scripts.lib.acceptance import acceptance_errors
        path, old = self.record("01")
        record = dict(self.context, format_version=1, requirements=old["requirements"],
                      results=["rename rejected"], verdict="pass")

        def errors(**changes):
            self.write(path, dict(record, **changes))
            return acceptance_errors(self.feature, context=self.context)

        self.assertTrue(errors())
        self.assertFalse(acceptance_errors(self.feature, "01", context=self.context))
        record.update(standards="pass", behavior="pass")
        self.assertFalse(errors())
        for field in record:
            self.write(path, {k: v for k, v in record.items() if k != field})
            self.assertTrue(acceptance_errors(self.feature, context=self.context), field)
        for changes in (dict(format_version=True), dict(format_version=2), dict(limitations=" "),
                        dict(verdict="fail"), dict(counterexamples={"case": ""}),
                        dict(results=["one", "two"]), dict(failures={"case": "inside"})):
            self.assertTrue(errors(**changes), changes)
        self.assertFalse(errors(failures={"case": "inside"}, exceptions={
            "case": dict(scope="preview", authorization="decision 4")}))
        for changes in (dict(verified=False), dict(required_commands=["build"]),
                        dict(counterexamples={"case": "reject"}), dict(limitations="preview")):
            self.assertTrue(acceptance_errors(self.feature, context=dict(self.context, **changes)))

    def test_risk_and_reuse_require_independent_current_proof(self):
        from scripts.api import acceptance_errors

        path, old = self.record("01")
        context = dict(self.context, high_risk=True, implementers=["dev"], main="lead",
                       verifier="reviewer", changed=True, impact="analysis-1",
                       reuse=True, reuse_allowed=True, inputs="PD-SALE",
                       scope="migration", results=["rename rejected"])
        self.write(path, dict(old, verifier="reviewer", impact_analysis="analysis-1"))

        def errors(**changes):
            return acceptance_errors(self.feature, context={**context, **changes})

        self.assertFalse(errors())
        for key, value in (("reuse_allowed", False), ("inputs", ""), ("scope", "other"),
                           ("results", ["different"]), ("commands", "other"),
                           ("environment", "linux"), ("gaps", ["critical"]),
                           ("impact", ""), ("implementers", ["reviewer"]),
                           ("main", "reviewer"), ("high_risk_findings", ["open"])):
            self.assertTrue(errors(**{key: value}), key)
        self.assertTrue(errors(high_risk=False))
        for key in ("complex_parallel", "cross_module", "cross_system"):
            self.assertFalse(errors(high_risk=False, **{key: True}))

    def test_joint_round_and_input_are_mandatory_when_required(self):
        from scripts.api import acceptance_errors, requirements_digest

        first, old = self.record("01")
        second, other = self.record("02")
        report = self.feature / "evidence/acceptance.md"
        report.parent.mkdir()
        context = dict(self.context, same_round=True, round_id="r2", inputs="PD-SALE",
                       scope="migration", published_issues=["01", "02"])

        def errors(**changes):
            self.write(first, {**old, "round_id": "r2", **changes})
            self.write(second, dict(other, round_id="r2"))
            self.write(report, dict(old, format_version=1, round_id="r2",
                                    requirements=requirements_digest(self.feature),
                                    same_round=True, results={"01": "joined", "02": "checked"},
                                    equivalence={"01": "same output"}))
            return acceptance_errors(self.feature, context=context)

        self.assertFalse(errors())
        for field, value in (("round_id", "r1"), ("inputs", "other"),
                             ("environment", "linux"), ("version", "old"), ("gaps", ["missing"])):
            self.assertTrue(errors(**{field: value}), field)
        context.pop("same_round")
        self.assertTrue(errors(round_id="r1"))
        context["published_issues"].append("03")
        self.assertTrue(errors())

    def test_exact_coverage_and_equivalence(self):
        from scripts.lib.acceptance import acceptance_errors, requirements_digest
        path, old = self.record("01")
        self.record("02")
        report = self.feature / "evidence/acceptance.md"
        report.parent.mkdir()
        final = dict(old, requirements=requirements_digest(self.feature))

        def errors(results, **fields):
            self.write(report, dict(final, results=results, **fields))
            return acceptance_errors(self.feature, context=self.context)

        for results in (["01 pass", "01 again"], ["01", "02"], ["ok", "ok"],
                        ["01 pass", "03 pass"]):
            self.assertTrue(errors(results))
        final["format_version"] = 1
        valid = {"01": "joined", "02": "checked"}
        for results in (["01 pass", "02 pass"], {"01": "ok"}, dict(valid, extra="ok"),
                        {"01": " ", "02": "ok"}):
            self.assertTrue(errors(results))
        self.assertFalse(errors(valid))
        for replacement in ('"01": "joined", "01": "extra"', '1: "joined"'):
            errors(valid)
            report.write_text(report.read_text().replace('"01": "joined"', replacement))
            self.assertTrue(acceptance_errors(self.feature, context=self.context))
        self.write(path, dict(old, version="previous"))
        self.assertTrue(errors(valid))
        final["requirements"] = requirements_digest(self.feature)
        self.assertTrue(errors(valid))
        self.assertFalse(errors(valid, equivalence={"01": "unchanged output on final build"}))
        final.pop("format_version")
        self.assertTrue(errors(["01 joined", "02 checked"]))
        self.assertFalse(errors(["01 joined", "02 checked"], equivalence={"01": "复验输出相同"}))

    def test_single_conflicts_and_compound_criteria(self):
        from scripts.lib.acceptance import acceptance_errors, requirements_digest
        from scripts.lib.tickets import parse_ticket
        path, old = self.record("01")
        report = self.feature / "evidence/acceptance.md"
        report.parent.mkdir()
        self.write(report, dict(old, requirements=requirements_digest(self.feature),
                                results=["01 integrated"]))
        self.assertFalse(acceptance_errors(self.feature, context=self.context))
        for record in (dict(old, version="previous"), dict(old, limitations="partial"),
                       dict(old, format_version=1)):
            self.write(path, record)
            self.write(report, dict(old, requirements=requirements_digest(self.feature),
                                    results=["01 integrated"]))
            before = self.snapshot()
            self.assertTrue(acceptance_errors(self.feature, context=self.context))
            self.assertTrue(acceptance_errors(self.feature, "01", context=self.context, final=True))
            self.assertEqual(before, self.snapshot())
        path.write_text(path.read_text().replace("Works", "Works - [x] More"))
        with self.assertRaises(ValueError):
            parse_ticket(path)

    def test_live_checkout(self):
        import subprocess
        from scripts.lib.acceptance import acceptance_errors, current_context
        path, old = self.record("01")

        def git(*args):
            subprocess.run(["git", "-C", self.root, "-c", "user.name=test",
                            "-c", "user.email=test@example.org", *args], check=True)

        git("init", "-q")
        git("commit", "--allow-empty", "--no-gpg-sign", "-qm", "base")
        (self.root / ".git/info/exclude").write_text("!.sdd-writer\n")
        product = self.root / "product"
        command = {"commands": "git status --short"}
        git("status", "--short")
        clean = current_context(self.feature, command)
        self.assertEqual(clean["dirty"], "clean")
        self.acquire()
        self.assertEqual(clean, current_context(self.feature, command))
        self.call("release", self.feature)
        self.assertEqual(clean, current_context(self.feature, command))
        self.write(path, dict(old, **clean, format_version=1))
        self.assertFalse(acceptance_errors(self.feature, context=command))
        product.write_text("first")
        self.assertTrue(acceptance_errors(self.feature, context=clean))
        first = current_context(self.feature, command)
        product.write_text("second")
        self.assertNotEqual(first["dirty"], current_context(self.feature, command)["dirty"])
        git("add", "product")
        staged = current_context(self.feature, command)
        product.write_text("third")
        self.assertNotEqual(staged["dirty"], current_context(self.feature, command)["dirty"])
        git("commit", "-qam", "change", "--no-gpg-sign")
        self.assertTrue(acceptance_errors(self.feature, context=clean))
        self.assertTrue(acceptance_errors(self.feature, context={}))


class PilotAcceptance(unittest.TestCase):
    setUp = test_ownership.Ownership.setUp
    invoke = test_ownership.Ownership.invoke
    call = test_ownership.Ownership.call

    def test_bound_candidate(self):
        import subprocess
        from scripts.lib.acceptance import current_context

        def git(root, *args):
            return subprocess.check_output(["git", "-C", root, *args], text=True).strip()

        main = self.root
        work = main / "integration"
        git(main, "init", "-q", "-b", "main")
        git(main, "-c", "user.name=test", "-c", "user.email=test@example.org",
            "commit", "--allow-empty", "--no-gpg-sign", "-qm", "base")
        base = git(main, "rev-parse", "HEAD")
        git(main, "worktree", "add", "-qb", "candidate", work)
        test_ownership.Ownership.ticket(self)
        ticket = self.feature / "issues/01-example.md"
        self.token = self.call(*self.acquire[:-1], work)["token"]
        self.call("claim", self.feature, "01", "--worker", "w", "--base", base,
                  "--branch", "candidate", *test_ownership.version(ticket))
        proof = self.feature / "evidence/base.txt"
        proof.parent.mkdir()
        proof.write_text("passed")
        self.call("baseline", self.feature, "01", "--workspace", work, "--evidence", "evidence/base.txt")
        ctx = dict(pilot_issue="01", version=base, commands="git status --short")
        with patch.dict(os.environ, SDD_TOKEN=self.token):
            git(work, "status", "--short")

            def primary():
                return (git(main, "rev-parse", "HEAD"), git(main, "reflog", "show", "HEAD"),
                        git(main, "config", "--list", "--show-origin"))

            before = primary()
            live = current_context(self.feature, ctx)
            self.assertEqual(live["workspace"], str(work))
            saved = ticket.read_text()
            ticket.write_text(saved.replace("worker: w", "worker: other"))
            with self.assertRaisesRegex(ValueError, "认领"):
                current_context(self.feature, live)
            ticket.write_text(saved)
            git(work, "branch", "-m", "other")
            with self.assertRaisesRegex(ValueError, "分支"):
                current_context(self.feature, live)
            git(work, "branch", "-m", "candidate")
            alias = main / "alias"
            alias.symlink_to(work)
            with self.assertRaisesRegex(ValueError, "路径"):
                current_context(self.feature, dict(ctx, workspace=str(alias)))
            with self.assertRaisesRegex(ValueError, "version"):
                current_context(self.feature, dict(ctx, version="0" * 40))
            writer = work / ".sdd-writer"
            original = writer.read_bytes()
            writer.write_text("null")
            with self.assertRaisesRegex(ValueError, "归属冲突"):
                current_context(self.feature, ctx)
            writer.write_bytes(original)
            proof.write_text("changed")
            with self.assertRaisesRegex(ValueError, "证据"):
                current_context(self.feature, ctx)
            proof.write_text("passed")
            from scripts.lib.acceptance import requirements_digest
            record = dict(format_version=1, verdict="pass", results=["passed"], standards="pass",
                          behavior="pass", requirements=requirements_digest(self.feature, "01"),
                          version=base, dirty="clean", commands=ctx["commands"], environment=live["environment"])
            test_tickets.Tickets.write(self, ticket, record)
            with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(live)):
                self.call("update", self.feature, "01", "--from", "claimed", "--to", "resolved",
                          "--worker", "w", *test_ownership.version(ticket))
                self.assertEqual(self.call("status", self.feature)["state"], "completed")
                with patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(dict(live, environment="other"))):
                    self.assertEqual(self.call("status", self.feature)["state"], "verifying")
                saved = ticket.read_text()
                ticket.write_text(saved.replace("Ship", "Revised"))
                self.assertEqual(self.call("status", self.feature)["state"], "verifying")
                ticket.write_text(saved)
                git(work, "-c", "user.name=test", "-c", "user.email=test@example.org",
                    "commit", "--allow-empty", "--no-gpg-sign", "-qm", "new")
                self.assertEqual(self.call("status", self.feature)["state"], "verifying")
            (work / "product").write_text("unexpected")
            with self.assertRaisesRegex(ValueError, "脏"):
                current_context(self.feature, ctx)

            git(self.feature, "init", "-q")
            with self.assertRaisesRegex(ValueError, "同仓"):
                current_context(self.feature, ctx)
            self.assertEqual(primary(), before)
            (self.feature / ".sdd-owner").rename(main / "saved-owner")
            with self.assertRaisesRegex(ValueError, "占用"):
                current_context(self.feature, live)

    def test_pilot_rejects_primary_when_tickets_are_in_linked_worktree(self):
        import subprocess
        from scripts.lib.acceptance import current_context

        main = self.root / "primary"
        main.mkdir()
        docs = self.root / "docs"

        def git(*args):
            return subprocess.check_output(["git", "-C", main, *args], text=True).strip()

        git("init", "-q", "-b", "candidate")
        git("-c", "user.name=test", "-c", "user.email=test@example.org",
            "commit", "--allow-empty", "--no-gpg-sign", "-qm", "base")
        base = git("rev-parse", "HEAD")
        git("worktree", "add", "-qb", "tickets", docs)
        self.feature = self.feature.rename(docs / self.feature.name)
        ticket = test_ownership.Ownership.ticket(self)
        self.token = self.call("acquire", self.feature, "--run", "r", "--workspace", main)["token"]
        self.call("claim", self.feature, "01", "--worker", "w", "--base", base,
                  "--branch", "candidate", *test_ownership.version(ticket))
        proof = self.feature / "evidence/base.txt"
        proof.parent.mkdir()
        proof.write_text("passed")
        self.call("baseline", self.feature, "01", "--workspace", main, "--evidence", "evidence/base.txt")
        with patch.dict(os.environ, SDD_TOKEN=self.token):
            git("status", "--short")
            ctx = current_context(self.feature, dict(version=base, commands="git status --short"))
            self.assertEqual((ctx["workspace"], ctx["dirty"]), (str(main), "clean"))
            with self.assertRaisesRegex(ValueError, "主工作树"):
                current_context(self.feature, dict(ctx, pilot_issue="01"))
