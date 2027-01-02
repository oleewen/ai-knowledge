"""Isolated host adapter over actual serial landings."""
import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import yaml

from execution import test_integration, test_ownership, test_startup
from scripts.lib import startup, integration
from scripts.lib.acceptance import requirements_digest


class Completion(unittest.TestCase):
    setUp = test_startup.Startup.setUp
    apply = test_startup.Startup.apply
    request = test_startup.Startup.request
    call = test_startup.Startup.call
    invoke = test_startup.Startup.invoke
    git = test_startup.Startup.git
    start = test_startup.Startup.start
    implement = test_integration.Serial.implement
    review = test_integration.Serial.review

    def prepare_host(self, land=None, single=False):
        self.repo = self.main
        self.git(self.main, "branch", "-m", "serial")
        paths = {"01": self.ticket}
        if not single:
            paths["02"] = test_ownership.Ownership.ticket(self, "02", ["01"])
        self.apply(self.prepare)
        self.enterContext(patch.dict(os.environ, SDD_TOKEN=self.token))
        if land is None:
            self.enterContext(patch.object(integration, "SERIAL_POLICY", self.review))
        heads = {}
        self.head = self.base
        for key, path in paths.items():
            args = self.start(self.main) if key == "01" else [
                "start", self.feature, key, "--run", "r", "--worker", "w",
                "--workspace", self.main, "--base", self.head,
                "--evidence", "evidence/base.txt", "--returned", "01"]
            self.assertIn("baseline", self.apply(args)["completed"])
            (self.main / key).write_text(key)
            self.git(self.main, "add", key)
            self.git(self.main, "-c", "user.name=T", "-c", "user.email=t@example.org",
                     "-c", "commit.gpgsign=false", "commit", "-qm", key)
            heads[key] = self.head = self.git(self.main, "rev-parse", "HEAD")
            self.implement(key, path)
            if land is None:
                startup.dispatch(self.args)
            else:
                land(key, path)
        self.context = dict(commands="test", environment="ci", published_issues=list(paths),
                            complex_parallel=True, main="main", implementers=["w"], verifier="qa", impact="diff")
        self.enterContext(patch.dict(os.environ, SDD_ACCEPTANCE_CONTEXT=json.dumps(self.context)))
        record = dict(format_version=1, version=self.head, dirty="clean", environment="ci",
                      commands="test", standards="pass", behavior="pass", verdict="pass")
        for key, path in paths.items():
            row = dict(record, requirements=requirements_digest(self.feature, key), results=["works"])
            path.write_text(path.read_text().replace("[ ]", "[x]") +
                            "\n```yaml\n" + yaml.safe_dump(row) + "```\n")
        if not single:
            report = self.feature / "evidence/acceptance.md"
            report.write_text("```yaml\n" + yaml.safe_dump(dict(
                record, requirements=requirements_digest(self.feature), verifier="qa",
                impact_analysis="diff", results={"01": "works", "02": "works"})) + "```\n")
        self.data = dict(run="r", workspace=str(self.main), base=self.head, candidate=self.head,
                         published_issues=list(paths), evidence="round", targets=["development"])
        self.facts = dict(candidate=self.head, published_issues=list(paths), evidence="round",
                          verification=dict(ok=True, phase="verified", candidate=self.head,
                                            tickets=heads, targets=["development"], gaps=[],
                                            tree=str(self.main), scope={"a": "01", "b": "02"},
                                            reviews={"high": "not_applicable"},
                                            checks=[dict(identity="unit", status="passed")]),
                          tickets={k: dict(candidate=self.head, review="pass", high_risk=False, results=["works"],
                                           checks=["unit"]) for k in paths})
        if land is None:
            self.enterContext(patch.object(startup, "COMPLETION_POLICY", lambda *_: self.facts))

    def complete(self, apply=False):
        args = SimpleNamespace(operation="complete", feature=self.feature, root=None, apply=apply)
        return startup.review(args, self.data.copy())

    def run_plan(self):
        self.data.update(revision=self.complete()["revision"], authorized=True, host_confirmed=True)
        return self.complete(True)

    def test_resume_skips_valid_ticket_and_waits_for_overall_review(self):
        self.prepare_host()
        second = self.facts["tickets"].pop("02")
        self.assertEqual(self.run_plan()["resolved"], ["01"])
        stamp = test_ownership.version(self.ticket)
        self.facts["tickets"]["02"] = second
        result = self.run_plan()
        self.assertEqual(result["resolved"], ["02"])
        self.assertEqual(test_ownership.version(self.ticket), stamp)
        self.assertEqual(result["acceptance"], "pending")
        self.assertEqual(result["delivery"], "pending")

    def test_preview_pins_referenced_evidence_even_when_bytes_are_unchanged(self):
        from hashlib import sha256

        self.prepare_host()
        proof = self.feature / "evidence/check.txt"
        proof.write_text("passed")
        line = "references:\n  evidence/check.txt: " + sha256(proof.read_bytes()).hexdigest()
        self.ticket.write_text(self.ticket.read_text().replace("verdict: pass", line + "\nverdict: pass"))
        self.data.update(authorized=True, host_confirmed=True, revision=self.complete()["revision"])
        proof.write_bytes(proof.read_bytes())
        with self.assertRaisesRegex(ValueError, "预览版本"):
            self.complete(True)

    def test_high_risk_review_and_coverage_precede_writes(self):
        self.prepare_host()
        stamp = test_ownership.version(self.ticket)
        proof = self.facts["verification"]
        first = self.facts["tickets"]["01"]
        for changes in (dict(candidate=self.base), dict(checks=["missing"]),
                        dict(review="pending"), dict(results=["wrong"])):
            with patch.dict(first, changes):
                self.assertEqual(self.complete()["ready"], [])
        with patch.dict(self.data, published_issues=["01"]):
            with self.assertRaises(ValueError):
                self.complete()
        with patch.dict(proof, candidate=self.base):
            with self.assertRaises(ValueError):
                self.complete()
        with patch.dict(proof["reviews"], high="pending"):
            with self.assertRaises(ValueError):
                self.complete()
        first.update(high_risk=True, standards_by="w", behavior_by="w")
        proof["reviews"]["high"] = "passed"
        self.assertEqual(self.complete()["ready"], [])
        first.update(standards_by="a", behavior_by="b")
        plan = self.complete()
        self.assertEqual(plan["ready"], ["01", "02"])
        self.data.update(authorized=True, host_confirmed=True, revision=plan["revision"])
        first["behavior_by"] = "c"
        with self.assertRaises(ValueError):
            self.complete(True)
        self.assertEqual(test_ownership.version(self.ticket), stamp)

    def test_complete_requires_independent_whole_review_and_live_migration_proofs(self):
        from scripts.api import acceptance_errors
        from hashlib import sha256

        self.prepare_host()
        self.run_plan()

        def errors():
            return acceptance_errors(self.feature)

        self.assertTrue(errors())
        path = self.feature / "evidence/replay.txt"
        path.write_text("installed closure and history")
        ref = {"evidence/replay.txt": sha256(path.read_bytes()).hexdigest()}
        consumers = {k: ["complete"] for k in ("F01", "F02", "F03", "F04", "F05", "F06", "R06")}
        self.facts.update(overall=dict(candidate=self.head, review="pass", coverage=["01", "02"],
                                       reviewer="reviewer", verifier="qa", verdict="pass", gaps=[]),
                          consumers=consumers, compatibility=dict(
                              candidate=self.head, auditor="audit", legacy_calls=[], gaps=[],
                              migration={k: {"complete": ref} for k in consumers},
                              signature=ref, recovery=ref, upgrade=ref, installation=ref, history=ref))
        self.assertFalse(errors())
        self.assertEqual(self.complete()["acceptance"], "completed")
        compat = self.facts["compatibility"]
        for field, bad in (("legacy_calls", ["old"]), ("signature", {}), ("upgrade", {}),
                           ("recovery", {}), ("auditor", "w"), ("candidate", self.base)):
            with patch.dict(compat, {field: bad}):
                self.assertTrue(errors(), field)
        with patch.dict(consumers, F01=["complete", "archive"]):
            self.assertTrue(errors())
        with patch.dict(self.facts["overall"], coverage=["01"]):
            self.assertTrue(errors())
        # The trusted host retains the approved final ticket bytes across release.
        sealed = {p.name: sha256(p.read_bytes()).hexdigest()
                  for p in (self.feature / "issues").glob("*.md")}
        self.call("release", self.feature)
        self.context["workspace"] = str(self.main)
        os.environ["SDD_ACCEPTANCE_CONTEXT"] = json.dumps(self.context)
        self.assertTrue(errors())
        self.facts["sealed_tickets"] = sealed
        self.assertFalse(errors())
        with patch.dict(sealed, {self.ticket.name: "0" * 64}):
            self.assertTrue(errors())
        path.write_text("changed")
        self.assertTrue(errors())

    def test_high_risk_axes_exclude_coordinator_and_verifier(self):
        self.prepare_host()
        self.facts["verification"]["reviews"]["high"] = "passed"
        for axis in ("standards_by", "behavior_by"):
            for who in ("main", "qa"):
                for row in self.facts["tickets"].values():
                    row.update(high_risk=True, standards_by="a", behavior_by="b")
                    row[axis] = who
                self.assertEqual(self.run_plan()["resolved"], [])
