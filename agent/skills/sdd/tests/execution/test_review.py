"""Review published Markdown tickets against an isolated candidate."""
import json
import subprocess
import sys
import unittest

from execution import test_verify
from tickets import test_publish


class Review(unittest.TestCase):
    def setUp(self):
        self.repo = test_verify.Verify()
        self.addCleanup(self.repo.doCleanups)
        self.repo.setUp()
        publisher = test_publish.Replay()
        self.addCleanup(publisher.doCleanups)
        publisher.setUp()
        self.feature = publisher.feature.resolve()
        batch = publisher.business()
        result = publisher.candidate(batch, publisher.digest(batch))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.root = self.repo.root

    def command(self, data, *flags):
        result = subprocess.run([sys.executable, "-B", test_publish.SKILL / "scripts/sdd.py",
                                 "review", self.feature, *flags], cwd=self.root,
                                input=json.dumps(data), text=True, capture_output=True)
        self.assertIn(result.returncode, (0, 1), result.stderr)
        self.assertTrue(result.stdout, result.stderr)
        return json.loads(result.stdout)

    def basis(self, base, candidate, **extra):
        result = self.command(dict(base=base, candidate=candidate, **extra))
        if not result["ok"]:
            raise ValueError(result)
        return result["basis"]

    def verify(self, data, plan, reports):
        return self.command(dict(verification=data, plan=plan, reports=reports), "--verify")

    def test_ticket_reads_design_and_separates_landing(self):
        basis = self.basis(self.repo.a, self.repo.e, issue="2", before=self.repo.d)
        self.assertIn("订单号必填", basis["design"]["2"])
        self.assertEqual(basis["commits"], [self.repo.d, self.repo.e])
        self.assertEqual(basis["landed"], [self.repo.e])
        self.assertEqual(basis["net"], ["two"])
        self.assertNotIn("1", basis["design"])
        with self.assertRaises(ValueError):
            self.basis(self.repo.d, self.repo.e, issue="2", before=self.repo.a)

    def plan(self, head):
        return dict(base=self.repo.a, main="main", verifier="qa", implementers=["dev"],
                    high_risk=True, interfaces=["申请→审核"], tickets={
                        "1": dict(base=self.repo.a, before=self.repo.a, candidate=self.repo.d),
                        "2": dict(base=self.repo.a, before=self.repo.d, candidate=head)})

    def reports(self, plan, head):
        reports = {}
        for key, source in [*plan["tickets"].items(), ("overall", dict(base=plan["base"],
                                                                       candidate=head))]:
            refs = {k: v for k, v in source.items() if k != "high_risk"}
            basis = self.basis(**refs, issue=None if key == "overall" else key)
            units = basis["units"].copy()
            if key == "overall":
                units.extend("interface:" + name for name in plan["interfaces"])
            reports[key] = [dict(axis=axis, reviewer=key + axis, basis=basis["digest"],
                                 units=units.copy(), verdict="pass", findings=[], gaps=[],
                                 result="缺订单号返回 400" if axis == "behavior" else "接口约束一致")
                            for axis in ("standards", "behavior")]
        return reports

    def test_review_controls_real_verification(self):
        runs = self.repo.project()
        head = self.repo.data["candidate"]
        plan = self.plan(head)
        data = dict(self.repo.data, integrated={"1": self.repo.d, "2": head},
                    scope={"申请": "1", "审核": "2"})
        reports = self.reports(plan, head)
        overall = reports.pop("overall")
        result = self.verify(data, plan, reports)
        self.assertFalse(result["ok"], result)
        self.assertFalse(runs.exists())
        plan["high_risk"] = False
        plan["verifier"] = "main"
        result = self.verify(data, plan, reports)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["reviews"]["regular"], "pending")
        self.assertTrue(runs.exists())
        reports["overall"] = overall
        overall[0]["findings"].append("跨票状态不一致")
        self.assertFalse(self.verify(data, plan, reports)["ok"])

    def test_acceptance_reconciles_independent_coverage(self):
        from scripts.api import acceptance_errors, requirements_digest
        head = self.repo.e
        plan = self.plan(head)
        reports = self.reports(plan, head)
        context = dict(workspace=str(self.root), environment="test", commands="pytest",
                       published_issues=["1", "2"], review_plan=plan, main="main",
                       verifier="qa", implementers=["dev"], high_risk=True)
        record = dict(format_version=1, version=head, dirty="clean", verifier="qa",
                      environment="test", commands="pytest", verdict="pass",
                      standards="pass", behavior="pass")

        def write(path, body, evidence):
            path.write_text(body + "## Evidence\n```yaml\n" + json.dumps(evidence) + "\n```\n")

        for key in ("1", "2"):
            path = self.feature / "issues" / (key + "-switch.md")
            body = path.read_text().split("## Evidence")[0].replace("status: pending", "status: resolved")
            write(path, body.replace("[ ]", "[x]"), dict(
                record, review=reports[key], requirements=requirements_digest(self.feature, key),
                results=["差异清零", "错误回切"]))
            self.assertEqual(acceptance_errors(self.feature, key, context=context), [])
        report = self.feature / "evidence/acceptance.md"
        report.parent.mkdir(exist_ok=True)
        overall = reports["overall"]

        def errors():
            write(report, "", dict(record, review=overall, requirements=requirements_digest(self.feature),
                                   results={"1": "申请通过", "2": "审核通过"}))
            return acceptance_errors(self.feature, context=context)

        self.assertEqual(errors(), [])
        for unit in ("file:one", "interface:申请→审核", "cross-ticket"):
            overall[1]["units"].remove(unit)
            self.assertTrue(errors(), unit)
            overall[1]["units"].append(unit)
        for who in ("dev", "qa", "1behavior", "overallstandards"):
            overall[1]["reviewer"] = who
            self.assertTrue(errors(), who)
        overall[:] = reports["1"]
        self.assertTrue(errors())

    def test_regular_ticket_can_overlap_after_high_reviews_pass(self):
        runs = self.repo.project()
        head = self.repo.data["candidate"]
        plan = self.plan(head)
        plan["tickets"]["2"]["high_risk"] = False
        data = dict(self.repo.data, integrated={"1": self.repo.d, "2": head},
                    scope={"申请": "1", "审核": "2"})
        reports = self.reports(plan, head)
        del reports["2"]
        result = self.verify(data, plan, reports)
        self.assertTrue(result["ok"], result)
        self.assertTrue(runs.exists())
        self.assertEqual(result["reviews"]["regular"], "pending")

    def test_high_risk_review_rejects_untrusted_missing_or_stale_evidence(self):
        runs = self.repo.project()
        head = self.repo.data["candidate"]
        plan = self.plan(head)
        data = dict(self.repo.data, integrated={"1": self.repo.d, "2": head},
                    scope={"申请": "1", "审核": "2"})
        reports = self.reports(plan, head)

        def blocked(inputs, reason):
            result = self.verify(inputs, plan, reports)
            self.assertFalse(result["ok"], result)
            self.assertIn(reason, result["gaps"])
            self.assertFalse(runs.exists())

        behavior = reports["overall"][1]
        reviewer = behavior["reviewer"]
        behavior["reviewer"] = "dev"
        blocked(data, "overall 审查身份、依据或覆盖不符")
        behavior["reviewer"] = reviewer

        second = reports.pop("2")
        blocked(data, "须先通过高风险审查并解除阻断")
        reports["2"] = second

        changed = self.repo.commit("fix")
        current = dict(data, candidate=changed)
        blocked(current, "overall 审查身份、依据或覆盖不符")
        result = self.verify(current, plan, self.reports(plan, changed))
        self.assertTrue(result["ok"], result)
        self.assertTrue(runs.exists())

    def test_reuse_only_unchanged_units_after_fix(self):
        self.repo.project()
        old = self.repo.data["candidate"]
        plan = self.plan(old)
        previous = self.reports(plan, old)["overall"]
        head = self.repo.commit("fix")
        data = dict(self.repo.data, candidate=head, integrated={"1": self.repo.d, "2": old},
                    scope={"申请": "1", "审核": "2"})
        reports = self.reports(plan, head)
        for row in reports["overall"]:
            row["units"].remove("file:one")
        for row in previous:
            row["units"] = ["file:one"]
        reports["overall"].extend(previous)
        plan["reuse"] = dict(previous=old, affected=["file:fix"], reason="仅补充独立用例")
        result = self.verify(data, plan, reports)
        self.assertTrue(result["ok"], result)
        plan["reuse"]["affected"].append("file:one")
        self.assertFalse(self.verify(data, plan, reports)["ok"])
        del plan["reuse"]["affected"]
        self.assertFalse(self.verify(data, plan, reports)["ok"])

    def test_conflict_resolution_is_a_separate_review_unit(self):
        repo = self.repo
        repo.git("checkout", "-qb", "worker", repo.d)
        (repo.root / "two").write_text("worker")
        repo.git("add", "two")
        worker = repo.commit("local")
        repo.git("checkout", "-qb", "landing", repo.e)
        with self.assertRaises(subprocess.CalledProcessError):
            repo.git("-c", "user.name=test", "-c", "user.email=test@example.org",
                     "merge", "--no-commit", "worker")
        self.assertIn("AA two", repo.git("status", "--short"))
        (repo.root / "two").write_text("resolved")
        repo.git("add", "two")
        merged = repo.commit("resolution")
        basis = self.basis(repo.a, merged, issue="2", before=repo.e)
        self.assertEqual(basis["merges"][merged], [repo.e, worker])
        self.assertEqual(basis["landed"], [worker, merged])
        self.assertEqual(basis["net"], ["local", "resolution", "two"])
        self.assertIn("merge:" + merged, basis["units"])

    def test_shared_revision_drift_blocks_combined_review_only(self):
        publisher = test_publish.Replay()
        self.addCleanup(publisher.doCleanups)
        publisher.setUp()
        batch = publisher.business()
        batch["confirmed"]["shared"]["C01"] = "v3"
        for row in batch["tickets"]:
            row["snapshot"]["shared"]["C01"] = "v3"
            row["outcome"] = row["outcome"].replace("C01 v2", "C01 v3")
        result = publisher.candidate(batch, publisher.digest(batch))
        self.assertEqual(result.returncode, 0, result.stderr)
        relative = "issues/2-switch.md"
        (self.feature / relative).write_bytes((publisher.feature / relative).read_bytes())
        first = self.basis(self.repo.a, self.repo.d, issue="1", before=self.repo.a)
        self.assertIn("C01 v2", first["design"]["1"])
        with self.assertRaisesRegex(ValueError, "C01"):
            self.basis(self.repo.a, self.repo.e)

    def single_unit(self):
        publisher = test_publish.Replay()
        self.addCleanup(publisher.doCleanups)
        publisher.setUp()
        batch = publisher.business()
        batch["tickets"].pop()
        del batch["confirmed"]["behaviors"]["审核"]
        result = publisher.candidate(batch, publisher.digest(batch))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.feature = publisher.feature.resolve()
        self.repo.project()
        head = self.repo.data["candidate"]
        plan = self.plan(head)
        plan.update(interfaces=[], tickets={"1": dict(base=self.repo.a, before=self.repo.a,
                                                     candidate=head, high_risk=False)})
        data = dict(self.repo.data, integrated={"1": head}, scope={"申请": "1"})
        reports = self.reports(plan, head)
        return data, plan, reports

    def test_recovery_requires_context_for_published_behavior_snapshot(self):
        from scripts.lib.review import reconcile
        from scripts.lib.tickets import Snapshot

        view = Snapshot(self.feature)
        with self.assertRaisesRegex(ValueError, "审查依据不完整"):
            reconcile(view, None, {"1": {}}, {})

    def test_single_acceptance_checks_separate_overall_review(self):
        from types import SimpleNamespace
        from scripts.lib.review import reconcile

        data, plan, reports = self.single_unit()
        view = SimpleNamespace(feature=self.feature)
        context = dict(plan, workspace=self.root, version=data["candidate"], review_plan=plan)
        ticket = dict(review=reports["1"])
        overall = dict(review=reports["overall"])
        reconcile(view, context, {"1": ticket}, ticket)
        reconcile(view, context, {"1": ticket}, overall)
        overall["review"][1]["findings"].append("申请状态不一致")
        with self.assertRaisesRegex(ValueError, "overall 审查阻断未解除"):
            reconcile(view, context, {"1": ticket}, overall)

    def test_single_unit_uses_strictest_review_once(self):
        data, plan, reports = self.single_unit()
        del reports["overall"]
        result = self.verify(data, plan, reports)
        self.assertTrue(result["ok"], result)
        reports["1"][1]["reviewer"] = reports["1"][0]["reviewer"]
        self.assertFalse(self.verify(data, plan, reports)["ok"])
