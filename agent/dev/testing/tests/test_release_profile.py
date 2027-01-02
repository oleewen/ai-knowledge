"""发行汇总入口：按 Full、Integration、架构和隔离安装检查决定放行。"""
import hashlib
import json
import os
import runpy
import shutil
import subprocess
from functools import partial
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from agent.dev.testing.tests.test_regression import TinyCheckout
from agent.dev.testing.regression import Gate
from agent.dev.testing.repository import acceptance
from agent.dev.testing.repository.release import summarize


ROOT = Path(__file__).resolve().parents[4]
RUN = ROOT / "agent/dev/testing/run.sh"
REPORTING = ROOT / "agent/dev/testing/reporting.py"


class ReleaseCheckout(TinyCheckout):
    def setUp(self):
        super().setUp()
        for name in ("task2_sample", "task6_sample", "ontology_generated"):
            (self.case.parent / f"test_{name}.py").write_text(
                "import unittest\nclass Sample(unittest.TestCase):\n    def test_ok(self): pass\n")
        # The reduced checkout has its own project preflight, without the monorepo inventory.
        (self.testing / "preflight.py").write_text(
            "from pathlib import Path\nassert Path('agent/skills/sdd/manifest.yaml').is_file()\n")
        imports = patch.object(sys, "path", [str(ROOT / "agent"), *sys.path])
        imports.start()
        self.addCleanup(imports.stop)
        env = patch.dict(os.environ, PYTHONPATH=str(ROOT / "agent"))
        env.start()
        self.addCleanup(env.stop)
        for name in ("skills/sdd", "skills/sdx-srs", "skills/kn-tag",
                     "modules/core/foundation/common/filesystem", "modules/core/foundation/common/git",
                     "modules/core/foundation/common/markdown", "modules/core/foundation/common/yaml",
                     "modules/core/foundation/common/runtime",  # Transitive dependency of git.
                     "modules/sdx/shared", "modules/sdx/srs",
                     "modules/knowledge/authoring/authoring/overview", "modules/knowledge/ontology/model",
                     "modules/knowledge/authoring/maintenance/tag"):
            shutil.copytree(ROOT / "agent" / name, self.repo / "agent" / name,
                            ignore=shutil.ignore_patterns("tests", "__pycache__"))
        fixtures = "agent/modules/sdx/srs/tests/fixtures"
        shutil.copytree(ROOT / fixtures, self.repo / fixtures)
        (self.repo / fixtures).parent.joinpath("suites.yaml").write_text(
            "suites: [{id: sample, runner: unittest, path: ., tags: [explicit]}]")
        tests = self.repo / "agent/skills/agent-install/tests"
        tests.mkdir(parents=True)
        (tests.parent / "manifest.yaml").write_text("kind: skill\nname: agent-install\n")
        (tests / "suites.yaml").write_text(
            "suites: [{id: agent-install-python, runner: pytest, path: .}]")
        (tests / "test_install.py").write_text(
            "def test_install():\n    with open(" + repr(str(self.repo.parent / "installer-calls"))
            + ", 'a') as f: print('installed', file=f)\n")


class ReleaseReuse(ReleaseCheckout, unittest.TestCase):
    def test_duplicate_cannot_replace_missing_installer_case(self):
        tests = "agent/skills/agent-install/tests"
        (self.repo / tests / "test_skill_package.py").write_text("def test_package(): pass\n")
        options = f"--keep-duplicates {tests}/test_install.py --ignore={tests}/test_skill_package.py"
        with patch.dict(os.environ, PYTEST_ADDOPTS=options):
            gate = Gate(self.repo)
            state = gate.ensure()
            root = gate.root / state["round_id"]
            self.assertEqual(["installed"] * 2,
                             (self.repo.parent / "installer-calls").read_text().splitlines())
            with self.assertRaisesRegex(ValueError, "安装器功能覆盖"):
                acceptance.reference(self.repo, root, state)

    def test_collected_but_skipped_installer_case_cannot_supply_coverage(self):
        tests = self.repo / "agent/skills/agent-install/tests"
        (tests / "test_more.py").write_text(
            "import pytest\ndef test_rollback(): pytest.skip('unavailable')\n")
        gate = Gate(self.repo)
        state = gate.ensure()
        with self.assertRaisesRegex(ValueError, "passed.*test_rollback"):
            acceptance.reference(self.repo, gate.root / state["round_id"], state)

    def test_filtered_installer_success_cannot_supply_full_coverage(self):
        tests = self.repo / "agent/skills/agent-install/tests"
        (tests / "test_more.py").write_text("def test_error(): pass\ndef test_rollback(): pass\n")
        for options in ("-k test_install", "--ignore=agent/skills/agent-install/tests/test_more.py"):
            with self.subTest(options=options), patch.dict(os.environ, PYTEST_ADDOPTS=options):
                self.check_filtered_report(options)

    def check_filtered_report(self, options):
        gate = Gate(self.repo)
        state = gate.ensure()
        root = gate.root / state["round_id"]
        report = json.loads((root / "full/report.json").read_bytes())
        row, = [r for r in report["results"] if r["identity"] == acceptance.INSTALLER]
        self.assertEqual(row["details"]["cases"], 1)
        log = (root / "full" / row["evidence"]["artifact"]).read_text()
        if options.startswith("-k"):
            self.assertIn("1 passed, 2 deselected", log)
        else:
            self.assertNotIn("deselected", log)
        with self.assertRaisesRegex(ValueError, "安装器功能覆盖"):
            acceptance.reference(self.repo, root, state)

    def test_release_then_source_apply_reuses_only_this_checkout(self):
        calls = self.repo.parent / "calls"
        self.rules.write_text('REPOSITORY_QUICK=(smoke)\nrun_suite() { echo full >> "$CALLS"; echo OK; }\n')
        self.case.write_text(self.case.read_text() +
                             f"    def test_count(self):\n        with open({str(calls)!r}, 'a') as out: print('integration', file=out)\n")
        shutil.copytree(ROOT / "agent/dev/architecture", self.repo / "agent/dev/architecture")
        sample = self.repo / "agent/skills/sample"
        sample.mkdir(parents=True)
        (sample / "SKILL.md").write_text("---\nname: sample\n---\nhello")
        (sample / "manifest.yaml").write_text(json.dumps(dict(
            schema=2, kind="skill", name="sample", version="2026.1228.1",
            contract="1.0.0", exports={"entry": "SKILL.md"},
            distribution={"include": ["manifest.yaml", "SKILL.md"]})))
        env = dict(os.environ, CALLS=str(calls))
        for key in ("RELEASE_EVIDENCE_ROOT", "TEST_ROUND_ID", "TEST_BASELINE"):
            env.pop(key, None)
        result = subprocess.run(["bash", self.testing / "run.sh", "--release"], cwd=self.repo,
                                env=env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        state = Gate(self.repo).preview()
        self.assertTrue(state["ready"])
        self.assertIn(state["round_id"], result.stdout)
        self.assertEqual(calls.read_text().splitlines(), ["full", "integration"])

        output = self.repo.parent / "release-output"
        repeated = subprocess.run(
            ["bash", self.testing / "run.sh", "--release", "--jobs", "1", "--results-dir", output],
            cwd=self.repo, env=env, text=True, capture_output=True)
        self.assertEqual(repeated.returncode, 0, repeated.stdout + repeated.stderr)
        report = json.loads((output / "report.json").read_text())
        source = Gate(self.repo).root / state["round_id"] / "full"
        full = json.loads((source / "report.json").read_text())
        self.assertTrue(full["results"])
        release = json.loads((output / "release.json").read_text())
        self.assertEqual(report, {**full, "release": release, "release_allowed": True})
        for name in ["results.tsv", *(row["evidence"]["artifact"] for row in full["results"])]:
            self.assertEqual((output / name).read_bytes(), (source / name).read_bytes())
        self.assertEqual(release["round_id"], state["round_id"])
        self.assertEqual(len(list(source.parent.glob("release-*/install/report.json"))), 2)
        self.assertEqual(calls.read_text().splitlines(), ["full", "integration"])

        self.assertEqual((self.repo.parent / "installer-calls").read_text().splitlines(), ["installed"])
        install = Path(release["evidence_root"]) / release["checks"]["install"]["evidence"]
        evidence = json.loads(install.read_bytes())
        self.assertEqual(evidence["reuse"]["cases"], 1)
        self.assertEqual(set(evidence["combinations"]), {"sdd", "sdx-srs+kn-tag"})

        adapter = ROOT / "agent/skills/agent-install/scripts/source_gate.py"
        home = self.repo.parent / "home"
        home.mkdir()
        installed = home / ".agents/skills/sample/SKILL.md"
        args = SimpleNamespace(action="preview", activate_home=False, allow_downgrade=False, approve="")
        with patch.object(sys, "path", [str(ROOT / "agent"), *sys.path]), patch.dict(os.environ, env):
            from modules.platform.distribution.installation.source_install import Install
            bind = runpy.run_path(str(adapter))["bind_and_apply"]
            request = Install(home, self.repo, ("sample",))
            plan = request.preview()
            bind(request, plan, args, self.repo)
            self.assertEqual(plan["regression"]["round_id"], state["round_id"])
            args.action = "apply"
            with self.assertRaisesRegex(ValueError, "重新预览"):
                bind(request, request.preview(), args, self.repo)
            self.assertFalse(installed.exists())
            args.approve = plan["approval"]
            bind(request, request.preview(), args, self.repo)
            self.assertEqual(installed.read_bytes(), (sample / "SKILL.md").read_bytes())
        self.assertEqual(calls.read_text().splitlines(), ["full", "integration"])
        other = self.repo.parent / "other"
        shutil.copytree(self.repo, other)
        subprocess.run([sys.executable, "-B", "-m", "agent.dev.testing.regression"],
                       cwd=other, env=env, check=True, capture_output=True)
        self.assertEqual(calls.read_text().splitlines(), ["full", "integration"] * 2)
        self.assertEqual((self.repo.parent / "installer-calls").read_text().splitlines(),
                         ["installed", "installed"])


class ReleaseProfile(ReleaseCheckout, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.set_round()

    def set_round(self):
        gate = Gate(self.repo)
        self.state = state = gate.ensure()
        self.round = state["round_id"]
        self.baseline = state["baseline"]
        self.batch = gate.root / self.round
        self.summarize = partial(summarize, repo=self.repo, round_id=self.round, baseline=self.baseline)

    def _standard(self, root, name, *, outcomes=None):
        folder = root / name
        if name == "install" and outcomes is None:
            acceptance.execute(self.repo, root, folder, self.state)
            return
        work = folder / "work"
        work.mkdir(parents=True, exist_ok=True)
        (folder / "results.tsv").write_text("suite\texit_code\tlog\n")
        entries = outcomes or [("suite", 0, "OK\n")]
        plan, status = [], []
        for label, code, text in entries:
            log = work / f"{label}.log"
            log.write_text(text, encoding="utf-8")
            plan.append(f"{label} {label}")
            if code is not None:
                status.append(f"{label}\t{code}\t{log}\t1\t1")
        (work / "plan").write_text("\n".join(plan) + "\n", encoding="utf-8")
        (work / "status.tsv").write_text("\n".join(status) + "\n", encoding="utf-8")
        env = {**os.environ, "TEST_ROUND_ID": self.round, "TEST_BASELINE": self.baseline}
        subprocess.run([sys.executable, "-B", str(REPORTING), str(folder), str(work)],
                       check=True, capture_output=True, text=True, env=env)

    def _architecture(self, root, findings=None, *, round_id=None, baseline=None):
        folder = root / "architecture"
        folder.mkdir(parents=True, exist_ok=True)
        findings = findings or []
        payload = {
            "findings": findings,
            "existing": [],
            "new": findings,
            "blind_spots": {"unsupported": ["dynamic_paths"], "skipped": {}},
        }
        digest = hashlib.sha256(json.dumps(
            payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")).hexdigest()
        payload.update(complete=True, round_id=round_id or self.round, baseline=baseline or self.baseline, evidence_digest=digest)
        (folder / "report.json").write_text(json.dumps(payload), encoding="utf-8")

    def valid_evidence(self, root):
        for name in ("full", "integration"):
            shutil.copytree(self.batch / name, root / name)
        self._standard(root, "install")
        self._architecture(root)

    def test_functional_pass_alone_cannot_prove_install(self):
        self._standard(self.batch, "install", outcomes=[("agent-install-python", 0, "OK\n")])
        self._architecture(self.batch)
        result = self.summarize(self.batch)
        self.assertFalse(result["release_allowed"])
        self.assertIn("组合", str(result["checks"]["install"]))

    def test_sdd_requires_transitive_runtime(self):
        self._standard(self.batch, "install")
        self._architecture(self.batch)
        result = self.summarize(self.batch)
        self.assertTrue(result["release_allowed"], result["checks"]["install"])

        path = self.batch / "install/sdd.json"
        record = json.loads(path.read_bytes())
        runtime = "core/foundation/common/runtime"
        record["installed"].pop(runtime)
        packages = record["lock"]["packages"]
        packages[:] = [p for p in packages if p["name"] != runtime]
        path.write_text(json.dumps(record))
        report = path.with_name("report.json")
        data = json.loads(report.read_bytes())
        data["combinations"]["sdd"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        report.write_text(json.dumps(data))

        result = self.summarize(self.batch)
        self.assertFalse(result["release_allowed"])
        self.assertIn("依赖闭包", str(result["checks"]["install"]))

    def test_rehashed_combination_requires_each_installed_root_and_closure(self):
        self._standard(self.batch, "install")
        self._architecture(self.batch)
        path = self.batch / "install/sdx-srs+kn-tag.json"
        report = path.with_name("report.json")
        record, original = path.read_bytes(), report.read_bytes()
        for label, mutate in (
            ("安装内容", lambda r: r.pop("installed", None)),
            ("kn-tag", lambda r: r["calls"].pop("kn-tag")),
            ("sdx-srs", lambda r: r["calls"]["sdx-srs"].update(exit_code=1)),
            ("轮次", lambda r: r.update(round_id="other")),
            ("依赖闭包", lambda r: r["lock"]["packages"].pop()),
            ("候选", lambda r: r["lock"]["packages"][0].update(artifact_sha256="0" * 64)),
        ):
            with self.subTest(label=label):
                changed = json.loads(record)
                mutate(changed)
                path.write_text(json.dumps(changed))
                data = json.loads(original)
                data["combinations"]["sdx-srs+kn-tag"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
                report.write_text(json.dumps(data))
                result = self.summarize(self.batch)
                self.assertFalse(result["release_allowed"])
                self.assertIn(label, str(result["checks"]["install"]))
        path.write_bytes(record)
        for field in ("reuse", "combinations"):
            data = json.loads(original)
            data[field].pop("cases" if field == "reuse" else "sdd")
            report.write_text(json.dumps(data))
            self.assertFalse(self.summarize(self.batch)["release_allowed"])
        report.write_bytes(original)
        self.assertTrue(self.summarize(self.batch)["release_allowed"])

    def test_same_installer_identity_with_narrower_command_is_not_reusable(self):
        suites = self.repo / "agent/skills/agent-install/tests/suites.yaml"
        suites.write_text(suites.read_text().replace("path: .", "path: test_install.py"))
        self.set_round()
        with self.assertRaisesRegex(ValueError, "安装器功能命令"):
            self._standard(self.batch, "install")

    def test_skipped_install_scenario_cannot_supply_reuse(self):
        sample = self.case.parent / "test_task2_sample.py"
        sample.write_text(sample.read_text().replace(
            "    def test_ok", "    @unittest.skip('missing')\n    def test_ok"))
        self.set_round()
        with self.assertRaisesRegex(ValueError, "test_task2_sample"):
            self._standard(self.batch, "install")

    def test_matching_reports_without_valid_round_receipt_cannot_release(self):
        self._standard(self.batch, "install")
        self._architecture(self.batch)
        (self.batch.parent / "current.json").write_text("{}")
        self.assertFalse(self.summarize(self.batch)["release_allowed"])

    def test_release_profile_ignores_model_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.valid_evidence(root)
            result = self.summarize(root)
            self.assertTrue(result["release_allowed"], result)
            self.assertEqual(result["behavior_evidence"], "NOT_REQUIRED")
            self.assertNotIn("evidence", result)
            evidence_root = root / "no-model-evidence"
            evidence_root.mkdir()
            self.valid_evidence(evidence_root)
            completed = subprocess.run(
                [sys.executable, str(self.testing / "repository/release.py"),
                 str(evidence_root), "--round-id", self.round, "--baseline", self.baseline],
                capture_output=True, text=True, cwd=ROOT,
                env={key: value for key, value in os.environ.items() if key != "CODEX_API_KEY"},
            )
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    def test_release_runner_preserves_callers_fingerprint(self):
        self._standard(self.batch, "install")
        self._architecture(self.batch)
        self.assertTrue(self.summarize(self.batch)["release_allowed"])
        env = dict(os.environ, TEST_ROUND_ID=self.round, TEST_BASELINE=self.baseline,
                   RELEASE_EVIDENCE_ROOT=str(self.batch))
        for changed in (False, True):
            with self.subTest(changed=changed):
                if changed:
                    env["PYTEST_ADDOPTS"] = env.get("PYTEST_ADDOPTS", "") + " -x"
                result = subprocess.run(["bash", self.testing / "run.sh", "--release", "--jobs", "1"],
                                        cwd=self.repo, env=env, capture_output=True, text=True)
                self.assertEqual(result.returncode, int(changed), result.stdout + result.stderr)
                self.assertEqual("回归输入指纹不符" in result.stdout, changed)

        logs = self.batch.parent / "measurements"
        releases = [json.loads(path.read_text()) for path in logs.glob("release-*.json")]
        self.assertCountEqual([row["conditions"]["outcome"] for row in releases], [True, False])
        for row in releases:
            self.assertEqual([event[1] for event in row["events"]],
                             ["full", "integration", "architecture", "install"])

    def test_each_missing_required_check_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.valid_evidence(root)
            for missing in ("integration", "full", "architecture", "install"):
                path = root / missing / "report.json"
                original = path.read_bytes()
                path.unlink()
                self.assertFalse(self.summarize(root)["release_allowed"])
                path.write_bytes(original)

    def test_empty_incomplete_and_non_pass_results_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.valid_evidence(root)
            for outcome_name, code, text in (("FAIL", 2, "FAILED\n"), ("ERROR", 2, "[ERROR] boom\n"),
                                             ("SKIP", 0, "[SKIP] no\n"), ("NOT_RUN", None, "")):
                self._standard(root, "full", outcomes=[("x", code, text)])
                report_path = root / "full" / "report.json"
                report = json.loads(report_path.read_text())
                self.assertFalse(self.summarize(root)["release_allowed"], outcome_name)
                self._standard(root, "full")
            report = json.loads((root / "full" / "report.json").read_text())
            report["complete"] = False
            (root / "full" / "report.json").write_text(json.dumps(report), encoding="utf-8")
            self.assertFalse(self.summarize(root)["release_allowed"])

    def test_contradictory_duplicate_and_unverified_rows_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.valid_evidence(root)
            path = root / "full" / "report.json"
            original = json.loads(path.read_text())
            mutations = [
                lambda r: r["results"][0].update(status="PASS", details={"outcome": "FAIL"}),
                lambda r: r["results"][0]["details"].update(exit_code=1),
                lambda r: r["results"].append(dict(r["results"][0])),
                lambda r: r["results"][0]["verification"].update(valid=False),
                lambda r: r.update(round_id="other-round"),
                lambda r: r.update(baseline="other-baseline"),
                lambda r: r.update(planned_identities=["another"]),
            ]
            for mutate in mutations:
                report = json.loads(json.dumps(original))
                mutate(report)
                path.write_text(json.dumps(report), encoding="utf-8")
                self.assertFalse(self.summarize(root)["release_allowed"])
            path.write_text(json.dumps(original), encoding="utf-8")

    def test_success_with_rehashed_failed_process_cannot_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.valid_evidence(root)
            path = root / "integration/report.json"
            report = json.loads(path.read_text())
            report["results"][0]["details"]["processes"][0]["timings"] = []
            report["evidence_digest"] = hashlib.sha256(json.dumps(
                report["results"], sort_keys=True, ensure_ascii=False,
                separators=(",", ":")).encode()).hexdigest()
            path.write_text(json.dumps(report))
            self.assertFalse(self.summarize(root)["release_allowed"])

    def test_rehashed_inconsistent_case_evidence_blocks_release(self):
        self._standard(self.batch, "install")
        self._architecture(self.batch)
        for suite, change in (
            ("full", {"cases": 0}),
            ("full", {"collected": ["x"], "skipped": ["x"], "slowest": []}),
            ("integration", {"cases": True}),
            ("integration", {"cases": 2}),
            ("integration", None),
        ):
            with self.subTest(suite=suite, change=change):
                path = self.batch / suite / "report.json"
                original = path.read_bytes()
                report = json.loads(original)
                details = report["results"][0]["details"]
                if change is None:
                    # 进程和汇总都声称额外收集了一个未计时的测试。
                    details["processes"][0]["collected"].append("never_ran")
                    details["collected"].append("never_ran")
                else:
                    details.update(change)
                report["evidence_digest"] = hashlib.sha256(json.dumps(
                    report["results"], sort_keys=True, ensure_ascii=False,
                    separators=(",", ":")).encode()).hexdigest()
                path.write_text(json.dumps(report))
                self.assertFalse(self.summarize(self.batch)["release_allowed"])
                path.write_bytes(original)

    def test_file_copy_skip_is_not_a_skipped_suite(self):
        log = "[skip] /tmp/dst\nPASS: 文件覆盖需明确授权\n总计: 1, 通过: 1, 失败: 0\n"
        self.rules.write_text("REPOSITORY_QUICK=(smoke)\nrun_suite() { cat <<'END'\n" + log + "END\n}\n")
        self.set_round()
        self._standard(self.batch, "install")
        self._architecture(self.batch)
        self.assertTrue(self.summarize(self.batch)["release_allowed"])

    def test_rehashed_failure_logs_block_both_gate_and_release(self):
        self._standard(self.batch, "install")
        self._architecture(self.batch)
        path = self.batch / "full/report.json"
        report = json.loads(path.read_text())
        receipt = self.batch.parent / "current.json"
        state = json.loads(receipt.read_text())
        gate = Gate(self.repo)
        for message in ("FAILED (failures=1)", "[ERROR] executor failed", "[FAIL] broken",
                        "s [100%]", ".E [100%]",
                        "FAIL: test_x", "[SKIP] unavailable", "[skip] offline",
                        "=== 1 failed in 0.2s ===", "   [ERROR] broken", "[FATAL] stopped",
                        "\033[31mFAILED\033[0m", "=== 2 skipped in 0.2s ===",
                        "=== 0 passed in 0.2s ===", "=== 2 deselected in 0.2s ===",
                        "Ran 2 tests in 0.1s\n\nOK (skipped=2)", "Ran 0 tests in 0.1s\nOK",
                        "总计: 2, 通过: 0, 失败: 0, 跳过: 2"):
            with self.subTest(message=message):
                log = self.batch / "full/suite.1"
                log.write_text(message + "\n")
                row = report["results"][0]
                row["details"]["cases"] = {"s [100%]": 1, ".E [100%]": 2}.get(message)
                row["evidence"]["sha256"] = hashlib.sha256(log.read_bytes()).hexdigest()
                report["evidence_digest"] = hashlib.sha256(json.dumps(
                    report["results"], sort_keys=True, ensure_ascii=False,
                    separators=(",", ":")).encode()).hexdigest()
                path.write_text(json.dumps(report))
                state["full"] = hashlib.sha256(path.read_bytes()).hexdigest()
                receipt.write_text(json.dumps(state))
                self.assertFalse(self.summarize(self.batch)["release_allowed"])
                self.assertEqual(gate.preview()["missing"], ["full"])

    def test_evidence_digest_mismatch_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.valid_evidence(root)
            path = root / "full" / "report.json"
            report = json.loads(path.read_text())
            report["evidence_digest"] = "0" * 64
            path.write_text(json.dumps(report), encoding="utf-8")
            self.assertFalse(self.summarize(root)["release_allowed"])

    def test_architecture_completed_zero_findings_is_valid_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.valid_evidence(root)
            self.assertTrue(self.summarize(root)["release_allowed"])
            self._architecture(root, [{"rule": "ARCH-03", "source": "x", "target": "dev/a"}])
            self.assertFalse(self.summarize(root)["release_allowed"])
            self._architecture(root)
            path = root / "architecture" / "report.json"
            report = json.loads(path.read_text())
            report["blind_spots"]["unsupported"] = "not-list"
            path.write_text(json.dumps(report), encoding="utf-8")
            self.assertFalse(self.summarize(root)["release_allowed"])

    def test_architecture_results_wrapper_cannot_bypass(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.valid_evidence(root)
            (root / "architecture" / "report.json").write_text(json.dumps({
                "complete": True, "results": [
                    {"identity": "repo", "status": "PASS", "details": {"outcome": "PASS", "exit_code": 0}}],
                "evidence_valid": True, "round_id": self.round, "baseline": self.baseline,
                "planned_identities": ["repo"], "status_counts": {"PASS": 1, "FAIL": 0, "SKIP": 0, "ERROR": 0, "NOT_RUN": 0},
                "evidence_digest": "0", "verification": {"valid": True, "errors": []},
            }), encoding="utf-8")
            self.assertFalse(self.summarize(root)["release_allowed"])

    def test_legacy_short_names_stay_selectable(self):
        for name in ("release", "architecture", "install", "compatibility"):
            result = subprocess.run(["bash", str(RUN), "--list", "--suite", name],
                                    capture_output=True, text=True, cwd=ROOT)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(result.stdout.strip())


if __name__ == "__main__":
    unittest.main()
