"""回归回执的复用、诊断及恢复。"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

from agent.dev.testing.regression import Gate, SUITES, fingerprint
from agent.dev.testing.tests.test_regression import TinyCheckout


class Receipt(TinyCheckout, unittest.TestCase):
    def test_pinned_checkout_without_lock_distinguishes_missing_from_invalid(self):
        os.environ.pop("SDD_UPSTREAM_ROOT", None)
        disabled = fingerprint(self.repo)
        os.environ["SDD_UPSTREAM_ROOT"] = str(self.repo.parent)
        missing = fingerprint(self.repo)
        self.assertNotEqual(disabled, missing)
        lock = self.repo / "agent/skills/sdd/tests/upstream/sources.lock.json"
        lock.parent.mkdir(parents=True)
        lock.write_text("{")
        with self.assertRaisesRegex(ValueError, "SDD_UPSTREAM_ROOT"):
            fingerprint(self.repo)

    def test_pinned_inputs_invalidate_only_for_selected_upstream_files(self):
        lock = self.repo / "agent/skills/sdd/tests/upstream/sources.lock.json"
        lock.parent.mkdir(parents=True)
        lock.write_text(json.dumps({"license_path": "LICENSE", "skills": {
            "demo": {"path": "skills/demo", "sha256": {"nested/doc.md": {}}}
        }}))
        source = self.repo.parent / "private-upstream"
        source.mkdir()
        os.environ.pop("SDD_UPSTREAM_ROOT", None)
        skipped = fingerprint(self.repo)
        os.environ["SDD_UPSTREAM_ROOT"] = str(source)
        empty = fingerprint(self.repo)
        self.assertNotEqual(empty, skipped)

        license_file = source / "LICENSE"
        license_file.write_text("private-license")
        doc = source / "skills/demo/nested/doc.md"
        doc.parent.mkdir(parents=True)
        target = source.parent / "private-target"
        target.write_text("private-one")
        doc.symlink_to(target)
        first = fingerprint(self.repo)
        self.assertNotEqual(first, empty)
        (source / "unrelated").write_text("ignored")
        os.environ["SDD_TOKEN"] = "private-secret"
        self.assertEqual(fingerprint(self.repo), first)
        for path in (target, license_file):
            original = path.read_bytes()
            path.write_bytes(b"x" * len(original))
            self.assertNotEqual(fingerprint(self.repo), first)
            path.write_bytes(original)
        doc.rename(doc.with_suffix(".missing"))
        self.assertNotEqual(fingerprint(self.repo), first)
        del os.environ["SDD_UPSTREAM_ROOT"]
        self.assertEqual(fingerprint(self.repo), skipped)

    def test_i05_reuse_requires_unchanged_external_inputs(self):
        sample = self.repo.parent / "private-path"
        manifest = sample / "agent/skills/sdd/manifest.yaml"
        manifest.parent.mkdir(parents=True)
        for key in ("SDD_I05_CANDIDATE", "SDD_I05_LEGACY"):
            with self.subTest(key=key), patch.dict(os.environ, {key: str(sample)}):
                manifest.write_text("private-one")
                gate = Gate(self.repo)
                os.environ["TEST_JOBS"] = "8"
                first = gate.ensure()
                os.environ["TEST_JOBS"] = "4"
                self.assertEqual(gate.ensure(), first)
                self.assertNotIn("private-", (gate.root / "current.json").read_text())
                manifest.write_text("private-two")
                state = gate.preview()
                self.assertEqual(state["missing"], ["full", "integration"])
                self.assertIn("repository", state["changes"])
                self.assertNotIn("private-", json.dumps(state))
                with self.assertRaises(ValueError):
                    gate.recheck(first)
                manifest.write_text("private-one")
                self.assertTrue(gate.preview()["ready"])
                del os.environ[key]
                state = gate.preview()
                self.assertFalse(state["ready"])
                self.assertIn("parameters", state["changes"])
                os.environ[key] = str(sample / "missing")
                with self.assertRaises(ValueError) as error:
                    gate.preview()
                self.assertNotIn("private-", str(error.exception))

    def test_scheduler_changes_reuse_both_reports(self):
        gate = Gate(self.repo)
        os.environ["TEST_JOBS"] = "8"
        with patch.dict(SUITES, full=[*SUITES["full"], "--jobs", "6"],
                        integration=[*SUITES["integration"], "--jobs=2"]):
            first = gate.ensure()
        for jobs in ("8", "4"):
            os.environ["TEST_JOBS"] = jobs
            self.assertEqual(Gate(self.repo).ensure(), first)

    def test_drift_is_classified_without_disclosing_values(self):
        gate = Gate(self.repo)
        gate.ensure()
        index = gate.root / "current.json"
        before = index.read_bytes()

        def check(category):
            state = Gate(self.repo).preview()
            self.assertEqual(state["missing"], ["full", "integration"])
            self.assertIn(category, state["changes"])
            self.assertNotIn("private-value", json.dumps(state))

        with patch.dict(os.environ, PYTEST_ADDOPTS="--jobs=private-value"):
            check("parameters")
        with patch.dict(SUITES, full=[*SUITES["full"], "--fail-fast"]):
            check("command")
        metadata = self.repo.parent / "demo-1.dist-info"
        metadata.mkdir()
        (metadata / "METADATA").write_text("Name: demo\nVersion: 1\n")
        with patch.object(sys, "path", [*sys.path, str(self.repo.parent)]):
            check("dependencies")
        tool = self.repo.parent / "bash"
        tool.write_text("#!/bin/sh\nexec bash \"$@\"\n")
        tool.chmod(0o755)
        with patch.dict(os.environ, TEST_BASH5=str(tool)):
            check("tools")
        self.case.write_text(self.case.read_text() + "# private-value")
        check("repository")
        self.assertEqual(index.read_bytes(), before)

    def test_coverage_drift_requires_new_round_even_with_unchanged_files(self):
        self.rules.write_text('REPOSITORY_QUICK=("${TEST_SELECTION:-smoke}")\nrun_suite() { echo OK; }\n')
        gate = Gate(self.repo)
        first = gate.ensure()
        with patch.dict(os.environ, TEST_SELECTION="different"):
            state = gate.preview()
            self.assertIn("plan", state["changes"])
            self.assertEqual(state["missing"], ["full", "integration"])
            self.assertNotEqual(gate.ensure()["round_id"], first["round_id"])

    def test_foreign_report_requires_full_round(self):
        gate = Gate(self.repo)
        first = gate.ensure()
        report = gate.root / first["round_id"] / "integration/report.json"
        report.write_text(json.dumps(dict(json.loads(report.read_text()), round_id="a" * 32)))
        self.assertEqual(gate.preview()["missing"], ["full", "integration"])
        self.assertNotEqual(first["round_id"], gate.ensure()["round_id"])

    def test_two_writers_share_one_execution(self):
        self.rules.write_text('REPOSITORY_QUICK=(smoke)\nrun_suite() { echo run >> ../runs; echo OK; }\n')
        with ThreadPoolExecutor(2) as pool:
            results = [pool.submit(Gate(self.repo).ensure) for _ in range(2)]
        self.assertEqual((self.repo.parent / "runs").read_text(), "run\n")
        self.assertEqual(results[0].result(), results[1].result())

    def test_index_records_actual_jobs_and_rejects_unproven_history(self):
        gate = Gate(self.repo)
        with patch.dict(SUITES, full=[*SUITES["full"], "--jobs=2"]):
            gate.ensure()
        index = gate.root / "current.json"
        receipt = json.loads(index.read_bytes())
        self.assertEqual(receipt["jobs"]["full"], 2)
        for field in ("baseline", "inputs"):
            index.write_text(json.dumps({k: v for k, v in receipt.items() if k != field}))
            state = gate.preview()
            self.assertEqual(state["changes"], ["unknown"])
            self.assertFalse(state["ready"])

    def test_missing_report_only_repairs_that_suite(self):
        gate = Gate(self.repo)
        first = gate.ensure()
        batch = gate.root / first["round_id"]
        report = batch / "integration/report.json"
        report.rename(batch / "interrupted")
        state = gate.preview()
        self.assertEqual(state["missing"], ["integration"])
        self.assertEqual(state["changes"], ["missing"])
        repaired = gate.ensure()
        self.assertEqual(first["round_id"], repaired["round_id"])
        self.assertEqual(first["full"], repaired["full"])

    def test_interrupted_runner_placeholder_preserves_completed_suite(self):
        gate = Gate(self.repo)
        first = gate.ensure()
        report = gate.root / first["round_id"] / "integration/report.json"
        report.write_text('{"complete": false, "results": []}')
        self.assertEqual(gate.preview()["missing"], ["integration"])
        self.assertEqual(gate.ensure()["full"], first["full"])

    def test_existing_lock_symlink_cannot_be_reused(self):
        gate = Gate(self.repo)
        gate.root.mkdir()
        outside = self.repo.parent / "outside"
        outside.write_text("untouched")
        (gate.root / "round.lock").symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "无法安全打开回归轮次锁"):
            gate.ensure()
        self.assertEqual(outside.read_text(), "untouched")
        self.assertFalse((gate.root / "current.json").exists())

    def test_lock_symlink_cannot_create_external_file(self):
        gate = Gate(self.repo)
        gate.root.mkdir()
        outside = self.repo.parent / "outside"
        (gate.root / "round.lock").symlink_to(outside)
        with self.assertRaises(ValueError):
            gate.ensure()
        self.assertFalse(outside.exists())

    def test_locked_recheck_detects_selection_change_without_running_planner(self):
        self.rules.write_text('REPOSITORY_QUICK=("${TEST_SELECTION:-smoke}")\n'
                              'echo plan >> ../plans\nrun_suite() { echo OK; }\n')
        gate = Gate(self.repo)
        evidence = gate.ensure()
        counter = self.repo.parent / "plans"
        before = counter.read_bytes()
        with patch.dict(os.environ, TEST_SELECTION="different"):
            with self.assertRaises(ValueError):
                gate.recheck(evidence)
        self.assertEqual(counter.read_bytes(), before)

    def test_preview_rejects_fifo_evidence_without_waiting_for_writer(self):
        gate = Gate(self.repo)
        state = gate.ensure()
        folder = gate.root / state["round_id"] / "integration"
        code = ("import json, sys; from agent.dev.testing.regression import Gate; "
                "print(json.dumps(Gate(sys.argv[1]).preview()))")
        for name in ("suite.1", "exit-code", "results.tsv", "report.json"):
            with self.subTest(name=name):
                path = folder / name
                original = path.with_name(name + ".original")
                path.rename(original)
                try:
                    os.mkfifo(path)
                    result = subprocess.run([sys.executable, "-B", "-c", code, self.repo],
                                            check=True, capture_output=True, timeout=5)
                    preview = json.loads(result.stdout)
                    self.assertFalse(preview["ready"])
                    self.assertEqual(preview["missing"], ["integration"])
                finally:
                    original.replace(path)
