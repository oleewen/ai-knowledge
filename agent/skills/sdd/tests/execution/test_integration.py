"""Isolated C02 fixture. No production switch or installed skill is changed."""
import json
import os
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from execution import test_ownership as helpers
from scripts.lib.ownership import dispatch


class Serial(unittest.TestCase):
    setUp = helpers.Ownership.setUp
    ticket = helpers.Ownership.ticket
    invoke = helpers.Ownership.invoke
    call = helpers.Ownership.call

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
             "-c", "commit.gpgsign=false", *args], cwd=self.repo, text=True).strip()

    def prepare(self):
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "serial")
        self.git("commit", "-qm", "base", "--allow-empty")
        self.path = self.ticket()
        for key in ("02", "03"):
            self.ticket(key, ["01"])
        self.token = self.call(*self.acquire[:-1], self.repo)["token"]
        self.enterContext(patch.dict(os.environ, SDD_TOKEN=self.token))
        self.base = self.git("rev-parse", "HEAD")
        self.claim("01", self.base)
        self.commit("01")
        self.implement("01", self.path)

    def claim(self, key, base, **kwargs):
        path = self.feature / "issues" / f"{key.split('#')[-1]}-example.md"
        self.call("claim", self.feature, key, "--worker", "w", "--base", base,
                  "--branch", "serial", *helpers.version(path), **kwargs)

    def commit(self, key):
        (self.repo / key).write_text(key)
        self.git("add", key)
        self.git("commit", "-qm", key)
        self.head = self.git("rev-parse", "HEAD")

    def implement(self, key, path):
        self.call("update", self.feature, key, "--worker", "w", "--from", "claimed",
                  "--to", "implemented", *helpers.version(path))
        _, stamp, _, digest = helpers.version(path)
        self.args = SimpleNamespace(action="integrate", feature=self.feature, root=None,
                                    issue=key, commit=self.head, expected_head=self.head,
                                    self_check="local pass", mtime_ns=stamp, sha256=digest)

    def enable_fixture(self):
        from scripts.lib import integration
        self.enterContext(patch.object(integration, "SERIAL_POLICY", self.review))

    def review(self, landing):
        self.assertEqual(landing["commits"], [self.head])
        self.assertEqual(landing["paths"], [self.args.issue])
        return dict(commits=landing["commits"], diff=landing["diff"], claim=landing["claim"],
                    scope="approved", handback="all returned", checks=[
            dict(command="local", inputs=self.head, coverage="unit", dependencies="v1",
                 environment="local", reuse=True, formal=False, run=lambda: True)])

    def test_interrupted_after_commit_unlocks_both_without_merging(self):
        self.prepare()
        self.assertEqual(self.call("status", self.feature)["ready"], [])
        self.enable_fixture()
        self.assertEqual(dispatch(self.args)["status"], "integrated")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.head)
        status = self.call("status", self.feature)
        self.assertEqual(status["ready"], ["02", "03"])
        self.assertEqual(status["acceptance"], "pending")
        result = subprocess.check_output(
            [sys.executable, "-B", helpers.CLI, "schedule", self.feature, "--limit", "2"],
            input=json.dumps(dict(active=[], candidates={"02": ["a"], "03": ["b"]})), text=True)
        self.assertEqual(set(json.loads(result)["batch"]), {"02", "03"})

    def test_checks_reuse_only_equivalent_receipts_and_recheck_after_failure(self):
        self.prepare()
        with self.assertRaisesRegex(ValueError, "^缺少宿主授权，禁止登记 integrated$"):
            dispatch(self.args)
        runs = []
        passed = False

        def run():
            runs.append("formal")
            return passed

        original = self.review

        def review(landing):
            data = original(landing)
            check, = data["checks"]
            context = {k: landing[k] for k in ("workspace", "identity", "head")}
            receipt = dict(context, **check, result="pass")
            receipt.pop("run")
            check.update(receipt=receipt, run=run)
            data["checks"].extend([dict(check, environment="changed"), dict(check, formal=True)])
            return data

        self.review = review
        self.enable_fixture()
        with self.assertRaisesRegex(ValueError, "检查失败"):
            dispatch(self.args)
        self.assertEqual(len(runs), 1)
        self.assertEqual(self.call("status", self.feature)["ready"], [])
        passed = True
        dispatch(self.args)
        self.assertEqual(len(runs), 3)

    def test_changed_run_on_both_leases_blocks_dependents(self):
        self.prepare()
        self.enable_fixture()
        dispatch(self.args)
        for path in (self.feature / ".sdd-owner", self.repo / ".sdd-writer"):
            owner = json.loads(path.read_bytes())
            path.write_text(json.dumps(dict(owner, run="replacement")))
        self.assertEqual(self.call("status", self.feature)["ready"], [])

    def test_rollback_to_first_landing_blocks_independent_claim(self):
        self.prepare()
        self.ticket("04")
        self.enable_fixture()
        dispatch(self.args)
        first = self.head
        self.claim("02", first)
        self.commit("02")
        self.implement("02", self.feature / "issues/02-example.md")
        dispatch(self.args)
        self.git("checkout", "-q", "-B", "serial", first)
        self.claim("04", first, fail=True)

    def test_serial_reuse_requires_actual_tip_and_no_outstanding_worker(self):
        self.prepare()
        self.enable_fixture()
        dispatch(self.args)
        with self.assertRaises(ValueError):
            dispatch(self.args)
        self.claim("02", self.base, fail=True)
        self.claim("02", self.head)
        self.claim("03", self.head, fail=True)
        self.commit("02")
        self.implement("02", self.feature / "issues/02-example.md")
        dispatch(self.args)
        self.assertEqual(self.call("status", self.feature)["ready"], ["03"])
        self.claim("03", self.head)
        self.commit("03")
        self.implement("03", self.feature / "issues/03-example.md")
        dispatch(self.args)
        self.assertEqual(self.call("status", self.feature)["state"], "verifying")

    def test_impact_and_signature_gate_implementation_even_with_valid_history(self):
        self.prepare()
        self.enable_fixture()
        dispatch(self.args)
        raw = self.path.read_text()
        from scripts.lib.acceptance import requirements_digest
        requirements = requirements_digest(self.feature, "01")
        for action, ready in (("reverify", ["02", "03"]), ("rework", [])):
            impact = dict(action=action, reason="changed", requirements=requirements)
            self.path.write_text(raw.replace("extra:", f"impact: {json.dumps(impact)}\nextra:"))
            self.assertEqual(self.call("status", self.feature)["ready"], ready)
        self.path.write_text(raw.replace("local pass", "forged"))
        self.assertEqual(self.call("status", self.feature)["ready"], [])
        self.path.write_text(raw)
        self.git("revert", "--no-edit", self.head)
        self.assertEqual(self.call("status", self.feature)["ready"], [])

    def test_no_registration_on_lock_conflict_drift_or_external_edit(self):
        from scripts.lib.ownership import locked
        self.prepare()
        self.enable_fixture()
        with locked(self.repo), self.assertRaisesRegex(ValueError, "正在写入"):
            dispatch(self.args)
        self.args.expected_head = self.base
        with self.assertRaises(ValueError):
            dispatch(self.args)
        self.args.expected_head = self.head
        original = self.path.read_bytes()
        (self.repo / "unknown").write_text("user")
        with self.assertRaises(ValueError):
            dispatch(self.args)
        self.assertEqual(self.path.read_bytes(), original)

    def test_external_edit_during_check_preserved(self):
        self.prepare()
        original = self.review
        external = self.path.read_bytes() + b"\r\n"

        def review(landing):
            data = original(landing)
            data["checks"][0]["run"] = lambda: bool(self.path.write_bytes(external))
            return data

        self.review = review
        self.enable_fixture()
        with self.assertRaises(ValueError):
            dispatch(self.args)
        self.assertEqual(self.path.read_bytes(), external)

    def test_missing_handback_or_another_commit_prevents_registration(self):
        self.prepare()
        original = self.review
        self.review = lambda landing: dict(original(landing), handback="")
        self.enable_fixture()
        with self.assertRaises(ValueError):
            dispatch(self.args)
        self.commit("foreign")
        with self.assertRaises(ValueError):
            dispatch(self.args)
        self.assertEqual(self.call("status", self.feature)["statuses"]["01"], "implemented")

    def test_new_workspace_must_contain_required_version(self):
        self.prepare()
        self.enable_fixture()
        dispatch(self.args)
        from scripts.lib.integration import contains_requirements
        from scripts.lib.tickets import inspect_feature
        graph = inspect_feature(self.feature)
        other = self.root / "other"
        self.git("worktree", "add", "-q", "--detach", str(other), self.base)
        self.assertFalse(contains_requirements(graph, "02", other))
        self.git("-C", str(other), "checkout", "-q", self.head)
        self.assertTrue(contains_requirements(graph, "02", other))

    def test_check_input_refresh_cannot_move_head_before_publication(self):
        self.prepare()
        original = self.review
        calls = []

        def review(landing):
            data = original(landing)
            calls.append(landing)
            if len(calls) == 2:
                self.commit("drift")
            return data

        self.review = review
        self.enable_fixture()
        with self.assertRaises(ValueError):
            dispatch(self.args)
        self.assertEqual(self.call("status", self.feature)["statuses"]["01"], "implemented")

    def test_live_proof_cannot_be_lost_by_legacy_release(self):
        self.prepare()
        self.enable_fixture()
        dispatch(self.args)
        self.call("release", self.feature, fail=True)
        self.claim("spec-one#02", self.head)

    def test_forged_claim_or_blank_self_check_is_not_registered(self):
        self.prepare()
        self.enable_fixture()
        original = self.path.read_text()
        self.path.write_text(original.replace("worker: w", "worker: other"))
        _, self.args.mtime_ns, _, self.args.sha256 = helpers.version(self.path)
        with self.assertRaisesRegex(ValueError, "归属"):
            dispatch(self.args)
        self.path.write_text(original)
        _, self.args.mtime_ns, _, self.args.sha256 = helpers.version(self.path)
        self.args.self_check = " "
        with self.assertRaises(ValueError):
            dispatch(self.args)

    def test_scope_review_must_account_for_every_commit_since_base(self):
        self.prepare()
        prior = self.head
        self.commit("follow-up")
        self.args.commit = self.args.expected_head = self.head
        original = self.review

        def review(landing):
            self.assertEqual(landing["commits"], [prior, self.head])
            self.assertEqual(landing["paths"], ["01", "follow-up"])
            return original(dict(landing, commits=[self.head], paths=["01"]))

        self.review = review
        self.enable_fixture()
        with self.assertRaises(ValueError):
            dispatch(self.args)

    def test_same_bytes_baseline_rewrite_after_temp_sync_blocks_publication(self):
        from scripts.lib.workspace import snapshot, verify
        self.prepare()
        self.enable_fixture()
        evidence = self.feature / "evidence" / "baseline"
        evidence.parent.mkdir(exist_ok=True)
        evidence.write_bytes(b"baseline")
        proof = snapshot(evidence)
        before = snapshot(self.path)
        sync = os.fsync

        def rewrite(fd):
            sync(fd)
            evidence.write_bytes(evidence.read_bytes())
            os.utime(evidence, ns=(proof[1], proof[1] + 1_000_000_000))

        with patch.object(os, "fsync", rewrite), self.assertRaisesRegex(ValueError, "外部修改"):
            dispatch(self.args, check=lambda: verify(evidence, proof))
        self.assertEqual(snapshot(self.path), before)
        self.assertEqual(self.call("status", self.feature)["ready"], [])

    def assess(self, action, **options):
        _, stamp, _, digest = helpers.version(self.path)
        args = dict(action="assess", feature=self.feature, root=None, issue="01",
                    expected_head=self.git("rev-parse", "HEAD"), mtime_ns=stamp,
                    sha256=digest, decision=[action, "接口变化", "回放失败"], problem="B06")
        return dispatch(SimpleNamespace(**dict(args, **options)))

    def resolve_pair(self):
        self.prepare()
        self.enable_fixture()
        dispatch(self.args)
        second = self.feature / "issues/02-example.md"
        self.claim("02", self.head)
        self.commit("02")
        self.implement("02", second)
        dispatch(self.args)
        for path in (self.path, second):
            path.write_text(path.read_text().replace("status: integrated", "status: resolved"))
        return second

    def test_reopen_first_resolved_ticket_at_latest_signed_head(self):
        self.resolve_pair()
        self.assertEqual(self.assess("rework")["status"], "pending")
        self.claim("01", self.head)
        self.assertEqual(self.git("rev-parse", "ticket-01-fix-1"), self.head)

    def test_forged_resolved_landing_blocks_reopen(self):
        second = self.resolve_pair()
        second.write_text(second.read_text().replace('"signature": "', '"signature": forged-', 1))
        before = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, "集成头不可用"):
            self.assess("rework")
        self.assertEqual(self.path.read_bytes(), before)

    def test_legacy_closure_neither_supplies_nor_blocks_a_repair_head(self):
        self.resolve_pair()
        legacy = self.ticket("04")
        legacy.write_text(legacy.read_text().replace("status: pending", "status: resolved")
                          + "## Evidence\n" + self.base + "\n")
        with self.assertRaisesRegex(ValueError, "集成头不可用"):
            self.assess("rework", expected_head=self.base)
        self.assertEqual(self.assess("rework")["status"], "pending")

    def test_rollback_of_resolved_landing_blocks_reopen(self):
        self.resolve_pair()
        self.git("checkout", "-q", "-B", "serial", "HEAD~1")
        with self.assertRaisesRegex(ValueError, "集成头不可用"):
            self.assess("rework")

    def test_repair(self):
        from scripts.lib.change import plan
        self.prepare()
        self.ticket("04")
        self.enable_fixture()
        dispatch(self.args)
        original = self.head
        result = plan(self.feature, ["01"], {"01": ("rework", "接口变化")})
        self.assertEqual(result["reopen"], ["01"])
        self.assertEqual(result["refresh"], ["02", "03"])
        self.assertEqual(self.assess("rework")["status"], "pending")
        self.assertEqual(self.call("status", self.feature)["ready"], ["01", "04"])
        self.claim("01", self.base, fail=True)
        branch = "ticket-01-fix-1"
        self.claim("01", original)
        self.assertEqual(self.git("rev-parse", branch), original)
        self.land_repair(branch, "fixed")
        self.assertEqual(self.path.read_text().count("SDD-Integration-v1 "), 2)
        self.assertIn(original, self.path.read_text())
        self.assertEqual(self.call("status", self.feature)["ready"], ["02", "03", "04"])

    def land_repair(self, branch, content):
        self.git("switch", "-q", branch)
        (self.repo / "01").write_text(content)
        self.git("commit", "-qam", "repair")
        self.head = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "serial")
        self.git("merge", "--ff-only", branch)
        self.implement("01", self.path)
        dispatch(self.args)

    def test_recheck(self):
        from scripts.lib.ownership import locked
        self.prepare()
        self.enable_fixture()
        dispatch(self.args)
        before = self.path.read_bytes()
        with locked(self.repo), self.assertRaises(ValueError):
            self.assess("reverify")
        self.assess("unaffected", decision=["unaffected", "无关章节",
                                           {"status": "verified", "evidence": "v1 兼容"}])
        self.assertEqual(self.path.read_bytes(), before)
        self.path.write_bytes(before.replace(b"status: integrated", b"status: resolved"))
        self.assertEqual(self.assess("reverify")["status"], "integrated")
        self.assertIn("reverify", self.path.read_text())
        self.assertEqual(self.git("rev-parse", "HEAD"), self.head)
        self.assertEqual(self.call("status", self.feature)["ready"], ["02", "03"])
        self.git("revert", "--no-edit", self.head)
        with self.assertRaises(ValueError):
            self.assess("reverify")

    def test_two_failed_repairs_stop_for_diagnosis(self):
        self.prepare()
        self.enable_fixture()
        dispatch(self.args)
        for number in (1, 2):
            self.assess("rework")
            branch = f"ticket-01-fix-{number}"
            self.git("branch", branch, self.head)
            self.claim("01", self.head)
            self.land_repair(branch, str(number))
        self.assertEqual(self.assess("rework")["status"], "blocked")
        self.assertIn("根因", self.path.read_text())
        self.assertEqual(self.call("status", self.feature)["ready"], [])

    def test_recheck_consumer_after_upstream_fix(self):
        self.prepare()
        self.enable_fixture()
        dispatch(self.args)
        self.claim("02", self.head)
        self.commit("02")
        consumer = self.feature / "issues/02-example.md"
        self.implement("02", consumer)
        dispatch(self.args)
        self.assess("rework")
        self.git("branch", "ticket-01-fix-1", self.head)
        self.claim("01", self.head)
        self.land_repair("ticket-01-fix-1", "fixed")
        from scripts.lib.tickets import inspect_feature
        self.assertNotIn("02", inspect_feature(self.feature)["integrated_heads"])
        self.path = consumer
        self.assess("reverify", issue="02")
        self.assertIn("02", inspect_feature(self.feature)["integrated_heads"])
        consumer.write_text(consumer.read_text().replace("回放失败", "伪造"))
        self.assertNotIn("02", inspect_feature(self.feature)["integrated_heads"])

    def test_rollback_before_assessment_freezes_repair(self):
        self.prepare()
        self.enable_fixture()
        dispatch(self.args)
        first = self.head
        self.claim("02", first)
        self.commit("02")
        self.implement("02", self.feature / "issues/02-example.md")
        dispatch(self.args)
        self.git("checkout", "-q", "-B", "serial", first)
        with self.assertRaisesRegex(ValueError, "恢复"):
            self.assess("rework")

    def test_repair_uses_new_independent_landing(self):
        self.prepare()
        other = self.ticket("04")
        self.enable_fixture()
        dispatch(self.args)
        self.assess("rework")
        self.claim("04", self.head)
        self.commit("04")
        self.implement("04", other)
        dispatch(self.args)
        self.claim("01", self.head)
        self.assertEqual(self.git("rev-parse", "ticket-01-fix-1"), self.head)

    def test_pending_repair_retains_lease_and_rejects_external_changes(self):
        self.prepare()
        self.enable_fixture()
        dispatch(self.args)
        with self.assertRaisesRegex(ValueError, "版本"):
            self.assess("rework", sha256="0" * 64)
        self.assess("rework")
        self.call("release", self.feature, fail=True)
        self.path.write_text(self.path.read_text().replace("ticket-01-fix-1", "other"))
        self.claim("01", self.head, fail=True)
        self.assertEqual(self.git("branch", "--list", "other"), "")

    def test_repair_branch_drift_during_review_blocks_publication(self):
        self.prepare()
        self.enable_fixture()
        dispatch(self.args)
        self.assess("rework")
        self.claim("01", self.head)
        branch = "ticket-01-fix-1"
        original = self.review

        def review(landing):
            data = original(landing)
            data["checks"][0]["run"] = lambda: not self.git("branch", "-f", branch, self.base)
            return data

        self.review = review
        self.enable_fixture()
        with self.assertRaisesRegex(ValueError, "修复分支"):
            self.land_repair(branch, "changed")
