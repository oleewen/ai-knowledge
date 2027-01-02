"""Exercise scheduling through the real gate and shell runner."""
from contextlib import redirect_stderr
import io
import json
import os
import platform
import subprocess
import sys
import unittest
from unittest.mock import patch

from agent.dev.testing.regression import Gate
from agent.dev.testing.sample_schedule import sample
from agent.dev.testing.tests.test_regression import TinyCheckout


class Scheduling(TinyCheckout, unittest.TestCase):
    def test_nested_suites_receive_one_slot_each(self):
        self.rules.write_text('REPOSITORY_QUICK=(first second)\n'
                              'run_suite() { echo "$TEST_JOBS" >> ../slots; echo OK; }\n')
        subprocess.run(["bash", self.testing / "run.sh", "--full", "--no-integration",
                        "--jobs", "2"], cwd=self.repo, check=True, capture_output=True)
        self.assertEqual((self.repo.parent / "slots").read_text().splitlines(), ["1", "1"])

    def schedule(self, gate, jobs=2, candidate=1, isolated=True, files=None):
        os.environ["TEST_JOBS"] = str(jobs)
        state = gate.preview()
        conditions = dict(machine=platform.platform(), tools=sys.version, jobs=jobs,
                          sample=state["inputs"]["plan"], baseline=state["baseline"],
                          isolated=isolated, outcome="PASS", load="low", coverage="same",
                          nested=1)
        rows = [dict(phase="round", temperature="cold", mode=mode,
                     measured_load=0 if mode == "on" else 1,
                     seconds=candidate if mode == "on" else 2, conditions=conditions)
                for mode in ["off", "on"] * 3]
        gate.root.mkdir(exist_ok=True)
        (gate.root / "schedule.json").write_text(json.dumps(
            dict(samples=rows, seconds=dict(full=1, integration=1), files=files or {})))

    def test_shared_label_cannot_hide_load_skew(self):
        os.environ["TEST_JOBS"] = "2"
        loads = [1] + [90, 1] * 3  # warmup, then alternating serial and parallel
        with patch("os.getloadavg", side_effect=[(n, n, n) for n in loads]):
            with self.assertRaisesRegex(ValueError, "实测负载"):
                sample(self.repo, "controlled")
        self.assertFalse((Gate(self.repo).root / "schedule.json").exists())

    def test_sample_schedule(self):
        self.case.with_name("test_second.py").write_text(self.case.read_text())
        os.environ["TEST_JOBS"] = "2"
        gate = Gate(self.repo)
        state = gate.ensure()
        current = (gate.root / "current.json").read_bytes()
        with patch("os.getloadavg", return_value=(0.0, 0.0, 0.0)):
            sample(self.repo, "controlled")
        profile = json.loads((gate.root / "schedule.json").read_text())
        rows = profile["samples"]
        self.assertEqual([r["mode"] for r in rows], ["off", "on"] * 3)
        self.assertEqual(len({r["round_id"] for r in rows}), 6)
        for row in rows:
            self.assertEqual(row["conditions"]["baseline"], state["baseline"])
            record, = [data for path in (gate.root / "measurements").glob("round-*")
                       if (data := json.loads(path.read_text()))["round_id"] == row["round_id"]]
            self.assertEqual(row["measured_load"], 0.0)
            self.assertEqual(record["elapsed"], row["seconds"])
            self.assertEqual(len(record["events"]), 3)
            slots = 1 if row["mode"] == "on" else 2
            self.assertEqual(row["jobs"], {"full": slots, "integration": slots})
        self.assertGreater(profile["files"]["test_example.py"], 0)
        self.assertEqual((gate.root / "current.json").read_bytes(), current)

    def test_sample_rejects_changed_cases_before_publication(self):
        os.environ["TEST_JOBS"] = "2"
        self.case.write_text(
            "import os, unittest\nclass Example(unittest.TestCase):\n"
            "    if os.environ.get('TMPDIR', '').rstrip('/').endswith('/integration'):\n"
            "        def test_changed(self): pass\n"
            "    def test_ok(self): pass\n")
        gate = Gate(self.repo)
        result = subprocess.run(
            [sys.executable, "-B", "-m", "agent.dev.testing.sample_schedule",
             "--isolated", "--load", "controlled"], cwd=self.repo, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("覆盖或跳过项变化", result.stderr)
        self.assertFalse((gate.root / "schedule.json").exists())

    def test_full_failure_drains_peer_and_repairs_only_full(self):
        gate = Gate(self.repo)
        self.rules.write_text('REPOSITORY_QUICK=(smoke)\nrun_suite() { '
                              'echo "$TMPDIR" >> ../roots; [[ -e ../fixed ]] || return 1; echo OK; }\n')
        self.case.write_text("import os, pathlib, unittest\nclass Check(unittest.TestCase):\n"
                             "    def test_peer(self):\n"
                             "        pathlib.Path(__file__).parents[4].joinpath('peer').write_text("
                             "os.environ['TMPDIR'])\n")
        self.schedule(gate)
        diagnostics = io.StringIO()
        with redirect_stderr(diagnostics), self.assertRaisesRegex(ValueError, "full 回归失败"):
            gate.ensure()
        output = diagnostics.getvalue()
        self.assertIn("[FAIL] smoke (exit 1)", output.splitlines(), output)
        self.assertEqual(output.count("[FAIL]"), 1, output)
        state = gate.preview()
        self.assertEqual(state["missing"], ["full"])
        self.assertNotEqual((self.repo.parent / "roots").read_text().strip(),
                            (self.repo.parent / "peer").read_text())
        (self.repo.parent / "fixed").touch()
        repaired = gate.ensure()
        self.assertEqual(repaired["round_id"], state["round_id"])
        self.assertEqual(repaired["integration"], state["integration"])

    def test_slow_first_then_released_slots_only_for_pending_files(self):
        gate = Gate(self.repo)
        self.rules.write_text('REPOSITORY_QUICK=(smoke)\nrun_suite() { '
                              'for ((i=0;i<100;i++)); do [[ ! -e ../started ]] || break; '
                              'sleep .01; done; echo OK; }\n')
        for name in ("example", "b", "c", "slow"):
            self.case.with_name(f"test_{name}.py").write_text(
                "import os, pathlib, time, unittest\nclass Check(unittest.TestCase):\n"
                "    def test_run(self):\n"
                "        root = pathlib.Path(__file__).parents[4]\n"
                "        self.assertEqual(os.environ['TEST_JOBS'], '1')\n"
                "        (root / 'started').touch()\n"
                "        time.sleep(.35)\n")
        self.schedule(gate, files={"test_slow.py": 10, "test_c.py": 2, "test_b.py": 2})
        gate.ensure()
        runs = [json.loads(p.read_text()) for p in (gate.root / "measurements").glob("suite-*")]
        run = next(row for row in runs if row.get("files"))
        self.assertEqual(run["peak_jobs"], 2)
        files = run["files"]
        self.assertEqual([row["name"] for row in files],
                         ["test_slow.py", "test_b.py", "test_c.py", "test_example.py"])
        self.assertEqual([row["jobs"] for row in files], [1, 2, 2, 2])
        self.assertLess(files[2]["start"], files[1]["end"])
        self.assertGreaterEqual(files[2]["start"], files[0]["end"])

    def test_unsafe_or_unprofitable_samples_keep_serial_order(self):
        self.rules.write_text('REPOSITORY_QUICK=(smoke)\nrun_suite() { '
                              'echo full >> ../order; echo OK; }\n')
        self.case.write_text("import pathlib, unittest\nclass Check(unittest.TestCase):\n"
                             "    def test_order(self):\n"
                             "        p = pathlib.Path(__file__).parents[4] / 'order'\n"
                             "        self.assertEqual(p.read_text(), 'full\\n')\n")
        gate = Gate(self.repo)
        for key, value in (("jobs", 1), ("isolated", False), ("coverage", "reduced"),
                           ("noisy", None), ("candidate", 3), ("nested", 2), ("baseline", "stale")):
            with self.subTest(key=key):
                self.schedule(gate, jobs=value if key == "jobs" else 2,
                              candidate=value if key == "candidate" else 1)
                profile = gate.root / "schedule.json"
                data = json.loads(profile.read_text())
                if key == "noisy":
                    for row, seconds in zip(data["samples"], [1, 100, 2, 1.99, 3, 1]):
                        row["seconds"] = seconds
                    profile.write_text(json.dumps(data))
                elif key not in ("jobs", "candidate"):
                    for row in data["samples"]:
                        row["conditions"][key] = value
                    profile.write_text(json.dumps(data))
                self.assertTrue(gate.ensure()["ready"])
                (gate.root / "current.json").rename(gate.root / key)
                (self.repo.parent / "order").rename(self.repo.parent / key)
        for path in (gate.root / "measurements").glob("round-*"):
            run = json.loads(path.read_text())
            self.assertLessEqual(run["events"][1][3], run["events"][2][2])

    def test_saved_profile_requires_comparable_measured_load(self):
        gate = Gate(self.repo)
        self.schedule(gate)
        path = gate.root / "schedule.json"
        profile = json.loads(path.read_text())
        for load in (90, None, -1, True):
            with self.subTest(load=load):
                for row in profile["samples"]:
                    row["measured_load"] = load if row["mode"] == "off" else 1
                path.write_text(json.dumps(profile))
                gate.ensure()
                receipt = json.loads((gate.root / "current.json").read_text())
                self.assertEqual(receipt["jobs"], {"full": 2, "integration": 2})
                (gate.root / "current.json").rename(gate.root / str(load))

    def test_explicit_suite_jobs_cannot_multiply_round_budget(self):
        from agent.dev.testing.regression import SUITES

        gate = Gate(self.repo)
        with patch.dict(SUITES, full=[*SUITES["full"], "--jobs=2"]):
            self.schedule(gate)
            gate.ensure()
        receipt = json.loads((gate.root / "current.json").read_text())
        self.assertEqual(receipt["jobs"], {"full": 1, "integration": 1})

    def test_missing_clock_does_not_drop_parallel_files(self):
        self.case.with_name("test_second.py").write_text(self.case.read_text())
        bash = subprocess.check_output(["bash", self.testing / "env.sh", "--bash"], text=True).strip()
        result = subprocess.run([bash, "-uc", 'unset EPOCHREALTIME; source "$@"', "bash",
                                 self.testing / "run.sh", "--suite", "integration", "--jobs", "2"],
                                cwd=self.repo, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)

    def test_single_file_does_not_reinherit_parent_budget(self):
        self.case.write_text("import os, unittest\nclass Check(unittest.TestCase):\n"
                             "    def test_slot(self): self.assertEqual(os.environ['TEST_JOBS'], '1')\n")
        result = subprocess.run(["bash", self.testing / "run.sh", "--suite", "integration",
                                 "--jobs=3"], cwd=self.repo, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout)
