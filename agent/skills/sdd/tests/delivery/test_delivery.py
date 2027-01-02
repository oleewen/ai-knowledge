"""Replay two isolated contributions and their joint acceptance."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier, Lock
import unittest
from unittest.mock import patch

from support.stage_support import EvidenceCase

ROOT = Path(__file__).resolve().parents[2]


class Delivery(unittest.TestCase):
    def test_delivery_and_retro_are_reachable_from_stage_and_index(self):
        refs = ROOT / "references"
        index = (refs / "README.md").read_text()
        self.assertIn("](stages/delivery.md)", index)
        self.assertIn("](workflow.md#6-复盘改进)", index)
        self.assertIn("](../workflow.md#6-复盘改进)", (refs / "stages/delivery.md").read_text())

    def test_joint_acceptance(self):
        cases = json.loads((ROOT / "evals/implementation.json").read_text())["evals"]
        case = next(c for c in cases if c["id"] == "implement-spec-E02")["A07"]
        with TemporaryDirectory() as tmp, ThreadPoolExecutor(4) as pool:
            root = Path(tmp)
            start = Barrier(2, timeout=5)

            def prepare(name):
                folder = root / name
                folder.mkdir()
                start.wait()
                (folder / "policy").write_text(case["fix"][name])

            list(pool.map(prepare, ["identity", "delivery"]))
            policy = dict(identity="order", delivery="unsafe")
            inputs = case["events"]
            for owner in ["delivery", "identity", None]:
                seen, sent = set(), []
                gate = Barrier(len(inputs), timeout=5)
                lock = Lock()

                def notify(event):
                    key = event[policy["identity"]]
                    stale = key in seen
                    gate.wait()
                    with lock:
                        if (key in seen if policy["delivery"] == "atomic" else stale):
                            return
                        seen.add(key)
                        sent.append(event["parcel"])

                list(pool.map(notify, inputs))
                if owner is None:
                    self.assertCountEqual(sent, case["expected"])
                    break
                self.assertNotEqual(sorted(sent), case["expected"])
                self.assertEqual(len(sent), 3 if owner == "delivery" else 1)
                failure = root / owner / "failure.json"
                failure.write_text(json.dumps(dict(inputs=inputs, actual=sent, version=policy)))
                inputs = json.loads(failure.read_text())["inputs"]
                self.assertEqual(inputs, case["events"])
                policy[owner] = (root / owner / "policy").read_text()


class Closeout(EvidenceCase):
    def setUp(self):
        super().setUp()
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, SDD_TIMING_DB=str(Path(folder) / "timing.db")))

    def test_no_resources_retry_reuses_verified_completion(self):
        task = self.call("evidence-append", "--new", "delivery", data=dict(
            stage="impact", version="v1", dependencies={}, result="passed",
            basis=["tests"], body="verified"))["task"]
        args = ("evidence-append", "--task", task)
        done = dict(stage="delivery", version="v1", dependencies={}, result="completed",
                    basis=["no resources"], body="verified")
        first = self.call(*args, data=done)
        self.assertTrue(first["written"])
        retry = self.call(*args, data=done)
        self.assertFalse(retry["written"])
        self.assertEqual(first["sequence"], retry["sequence"])
        self.call(*args, data=dict(done, version="v2"), expected=1)
        history = self.call("evidence-read", "--task", task)["records"]
        self.assertEqual([r["result"] for r in history], ["passed", "completed"])

    def test_retro_only_after_first_confirmed_completion(self):
        from scripts.lib.closeout import retro_action

        impact = dict(stage="impact", version="v1", dependencies={}, result="passed",
                      basis=["tests"], body="verified")
        start = self.call("evidence-append", "--new", "demo", data=impact)
        enabled = {"process_improvement": True}
        self.assertIsNone(retro_action(self.root, start, enabled, "full", available=True))
        args = ("evidence-append", "--task", start["task"])
        done = dict(impact, stage="delivery", result="completed")
        self.assertTrue(self.call(*args, data=done)["written"])
        cases = json.loads((ROOT / "evals/delivery.json").read_text())["evals"]
        for row in next(c for c in cases if c["id"] == "retro")["fixture"]["cases"]:
            with self.subTest(row=row), TemporaryDirectory() as folder:
                root = Path(folder).resolve() / "project"
                root.mkdir()
                with (patch.object(self, "root", root),
                      patch.dict(os.environ, SDD_TIMING_DB=str(root.parent / "timing.db"))):
                    receipt = self.call("evidence-append", "--new", "demo", data=done)
                    # Invalid preferences belong only to the prompt replay.
                    (root / ".sdd/config.yaml").write_text(json.dumps(row["preferences"]))
                    actual = retro_action(root, receipt, row["preferences"], row["request"],
                                          available=row["available"])
                    self.assertEqual(actual, row["expected"])
        retry = self.call(*args, data=done)
        self.assertIsNone(retro_action(self.root, retry, enabled, "full", available=True))

    def test_unfinished_delivery_never_prompts(self):
        from scripts.lib.closeout import retro_action

        for state in ("pending", "declined", "failed", "interrupted"):
            with self.subTest(state=state):
                data = dict(stage="delivery", version="v1", dependencies={}, result=state,
                            basis=["checklist"], body=state)
                receipt = self.call("evidence-append", "--new", "demo", data=data)
                self.call("evidence-append", "--task", receipt["task"],
                          data=dict(data, result="completed"), expected=1)
                for request in ("full", "/sdd /retro"):
                    self.assertIsNone(retro_action(self.root, receipt, {"process_improvement": True},
                                                   request, available=True))

    def test_first_receipt_and_missing_or_changed_evidence(self):
        from scripts.lib.closeout import retro_action

        done = dict(stage="delivery", version="v1", dependencies={}, result="completed",
                    basis=["no resources"], body="verified")
        receipt = self.call("evidence-append", "--new", "demo", data=done)
        self.assertEqual(set(receipt), {"ok", "task", "sequence", "path", "written"})
        self.assertEqual(receipt["sequence"], 1)
        Path(receipt["path"]).write_text("changed")
        self.assertIsNone(retro_action(self.root, receipt, {"process_improvement": True},
                                       "full", available=True))
        self.call("evidence-append", "--task", receipt["task"], data=done, expected=1)

    def record(self, task, result, basis, *, fail=False):
        target = ("--task", task) if task else ("--new", "sample")
        data = dict(stage="delivery", version="v1", dependencies={}, result=result,
                    basis=basis, body="verified")
        return self.call("evidence-append", *target, data=data, expected=int(fail))

    def test_each_approved_item_requires_its_own_progress(self):
        task = self.record(None, "pending", ["merge", "push"])["task"]
        self.record(task, "progress", ["merge"])
        self.record(task, "completed", ["done"], fail=True)
        self.record(task, "progress", ["push"])
        self.assertTrue(self.record(task, "completed", ["done"])["written"])

    def test_decline_requires_new_approval_and_fresh_progress(self):
        task = self.record(None, "pending", ["merge"])["task"]
        self.record(task, "declined", ["merge"])
        self.record(task, "progress", ["merge"])
        self.record(task, "completed", ["done"], fail=True)
        self.record(task, "pending", ["merge"])
        self.record(task, "completed", ["done"], fail=True)
        self.record(task, "progress", ["merge"])
        self.assertTrue(self.record(task, "completed", ["done"])["written"])

    def test_reusing_receipt_cannot_repeat_prompt(self):
        from scripts.lib.closeout import retro_action

        receipt = self.record(None, "completed", ["no operations"])
        config = self.root / ".sdd/config.yaml"
        config.write_text("process_improvement: true\n")
        enabled = {"process_improvement": True}
        self.assertTrue(retro_action(self.root, receipt, enabled, "full", available=True))
        self.assertIsNone(retro_action(self.root, receipt.copy(), enabled, "full", available=True))
        script = """import json, sys
from scripts.lib.closeout import retro_action
assert retro_action(sys.argv[1], json.loads(sys.argv[2]), {"process_improvement": True},
                    "/sdd /retro", available=True) is None
"""
        subprocess.run([sys.executable, "-B", "-c", script, self.root, json.dumps(receipt)],
                       cwd=ROOT, check=True)
        self.assertEqual(len(self.call("evidence-read", "--task", receipt["task"])["records"]), 1)
        self.call("evidence-cleanup", "--task", receipt["task"], data=None)
        self.assertFalse(Path(receipt["path"]).parent.exists())

    def test_caller_cannot_enable_disabled_project(self):
        from scripts.lib.closeout import retro_action

        receipt = self.record(None, "completed", ["no operations"])
        config = self.root / ".sdd/config.yaml"
        config.write_text("process_improvement: false\n")
        self.assertIsNone(retro_action(self.root, receipt, {"process_improvement": True},
                                       "full", available=True))
        self.assertEqual(config.read_text(), "process_improvement: false\n")

    def test_duplicate_or_substituted_item_cannot_complete_checklist(self):
        for replacement in ("merge", "other"):
            with self.subTest(replacement=replacement):
                task = self.record(None, "pending", ["merge", "push"])["task"]
                self.record(task, "progress", ["merge"])
                self.record(task, "progress", [replacement])
                self.record(task, "completed", ["done"], fail=True)

    def test_git_candidate_cannot_complete_after_head_drift_without_operations(self):
        from scripts.lib.recovery.baseline import git

        git(self.root, "init", "-b", "delivery")
        commit = ("-c", "user.name=test", "-c", "user.email=test@example.org",
                  "commit", "--allow-empty", "-m", "sample")
        git(self.root, *commit)
        candidate = git(self.root, "rev-parse", "HEAD")
        git(self.root, *commit)
        done = dict(stage="delivery", version=candidate, dependencies={}, result="completed",
                    basis=["no operations"], body="verified")
        self.call("evidence-append", "--new", "demo", data=done, expected=1)

    def test_short_candidate_must_resolve_to_current_head(self):
        from scripts.lib.recovery.baseline import git

        git(self.root, "init", "-b", "delivery")
        commit = ("-c", "user.name=test", "-c", "user.email=test@example.org",
                  "commit", "--allow-empty", "-m", "sample")
        git(self.root, *commit)
        done = dict(stage="delivery", version=git(self.root, "rev-parse", "--short", "HEAD"),
                    dependencies={}, result="completed", basis=["no operations"], body="verified")
        self.call("evidence-append", "--new", "first", data=done)
        git(self.root, *commit)
        self.call("evidence-append", "--new", "second", data=done, expected=1)
