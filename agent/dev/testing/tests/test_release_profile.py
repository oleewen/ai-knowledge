"""发行汇总入口：仅按 Full、架构和隔离安装检查决定放行。"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
RUN = ROOT / "agent/dev/testing/run.sh"
REPORTING = ROOT / "agent/dev/testing/reporting.py"
ROUND = "r-test-01"
BASELINE = "b-test-01"


class ReleaseProfile(unittest.TestCase):
    def _standard(self, root, name, *, outcomes=None):
        folder = root / name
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
        env = {**os.environ, "TEST_ROUND_ID": ROUND, "TEST_BASELINE": BASELINE}
        subprocess.run([sys.executable, "-B", str(REPORTING), str(folder), str(work)],
                       check=True, capture_output=True, text=True, env=env)

    def _architecture(self, root, findings=None, *, round_id=ROUND, baseline=BASELINE):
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
        payload.update(complete=True, round_id=round_id, baseline=baseline, evidence_digest=digest)
        (folder / "report.json").write_text(json.dumps(payload), encoding="utf-8")

    def valid_evidence(self, root):
        for name in ("full", "install"):
            self._standard(root, name)
        self._architecture(root)

    def test_release_profile_ignores_model_reports(self):
        from agent.dev.testing.repository.release import summarize
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.valid_evidence(root)
            result = summarize(root, round_id=ROUND, baseline=BASELINE)
            self.assertTrue(result["release_allowed"], result)
            self.assertEqual(result["behavior_evidence"], "NOT_REQUIRED")
            self.assertNotIn("evidence", result)
            evidence_root = root / "no-model-evidence"
            evidence_root.mkdir()
            self.valid_evidence(evidence_root)
            completed = subprocess.run(
                [sys.executable, str(ROOT / "agent/dev/testing/repository/release.py"),
                 str(evidence_root), "--round-id", ROUND, "--baseline", BASELINE],
                capture_output=True, text=True, cwd=ROOT,
                env={key: value for key, value in os.environ.items() if key != "CODEX_API_KEY"},
            )
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    def test_each_missing_required_check_blocks(self):
        from agent.dev.testing.repository.release import summarize
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.valid_evidence(root)
            for missing in ("full", "architecture", "install"):
                (root / missing / "report.json").unlink()
                self.assertFalse(summarize(root, round_id=ROUND, baseline=BASELINE)["release_allowed"])
                if missing == "architecture":
                    self._architecture(root)
                else:
                    self._standard(root, missing)

    def test_empty_incomplete_and_non_pass_results_block(self):
        from agent.dev.testing.repository.release import summarize
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.valid_evidence(root)
            for outcome_name, code, text in (("FAIL", 2, "FAILED\n"), ("ERROR", 2, "[ERROR] boom\n"),
                                             ("SKIP", 0, "[SKIP] no\n"), ("NOT_RUN", None, "")):
                self._standard(root, "full", outcomes=[("x", code, text)])
                report_path = root / "full" / "report.json"
                report = json.loads(report_path.read_text())
                self.assertFalse(summarize(root, round_id=ROUND, baseline=BASELINE)["release_allowed"], outcome_name)
                self._standard(root, "full")
            report = json.loads((root / "full" / "report.json").read_text())
            report["complete"] = False
            (root / "full" / "report.json").write_text(json.dumps(report), encoding="utf-8")
            self.assertFalse(summarize(root, round_id=ROUND, baseline=BASELINE)["release_allowed"])

    def test_contradictory_duplicate_and_unverified_rows_block(self):
        from agent.dev.testing.repository.release import summarize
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
                self.assertFalse(summarize(root, round_id=ROUND, baseline=BASELINE)["release_allowed"])
            path.write_text(json.dumps(original), encoding="utf-8")

    def test_evidence_digest_mismatch_blocks(self):
        from agent.dev.testing.repository.release import summarize
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.valid_evidence(root)
            path = root / "full" / "report.json"
            report = json.loads(path.read_text())
            report["evidence_digest"] = "0" * 64
            path.write_text(json.dumps(report), encoding="utf-8")
            self.assertFalse(summarize(root, round_id=ROUND, baseline=BASELINE)["release_allowed"])

    def test_architecture_completed_zero_findings_is_valid_evidence(self):
        from agent.dev.testing.repository.release import summarize
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.valid_evidence(root)
            self.assertTrue(summarize(root, round_id=ROUND, baseline=BASELINE)["release_allowed"])
            self._architecture(root, [{"rule": "ARCH-03", "source": "x", "target": "dev/a"}])
            self.assertFalse(summarize(root, round_id=ROUND, baseline=BASELINE)["release_allowed"])
            self._architecture(root)
            path = root / "architecture" / "report.json"
            report = json.loads(path.read_text())
            report["blind_spots"]["unsupported"] = "not-list"
            path.write_text(json.dumps(report), encoding="utf-8")
            self.assertFalse(summarize(root, round_id=ROUND, baseline=BASELINE)["release_allowed"])

    def test_architecture_results_wrapper_cannot_bypass(self):
        from agent.dev.testing.repository.release import summarize
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.valid_evidence(root)
            (root / "architecture" / "report.json").write_text(json.dumps({
                "complete": True, "results": [
                    {"identity": "repo", "status": "PASS", "details": {"outcome": "PASS", "exit_code": 0}}],
                "evidence_valid": True, "round_id": ROUND, "baseline": BASELINE,
                "planned_identities": ["repo"], "status_counts": {"PASS": 1, "FAIL": 0, "SKIP": 0, "ERROR": 0, "NOT_RUN": 0},
                "evidence_digest": "0", "verification": {"valid": True, "errors": []},
            }), encoding="utf-8")
            self.assertFalse(summarize(root, round_id=ROUND, baseline=BASELINE)["release_allowed"])

    def test_legacy_short_names_stay_selectable(self):
        for name in ("release", "architecture", "install", "compatibility"):
            result = subprocess.run(["bash", str(RUN), "--list", "--suite", name],
                                    capture_output=True, text=True, cwd=ROOT)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(result.stdout.strip())


if __name__ == "__main__":
    unittest.main()
