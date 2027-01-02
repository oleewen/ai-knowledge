"""Exercise the distributed CLI in a separate host deployment and disposable Git repos."""
import json
import os
import shutil
import subprocess
import sys
import unittest
from hashlib import sha256

import yaml

from execution import test_ownership, test_startup


class LandingHost(unittest.TestCase):
    def prepare(self, parallel=False, content="change\n"):
        f = self.fixture = test_startup.Startup()
        f.setUp()
        self.addCleanup(f.doCleanups)
        if parallel:
            f.prepare[-1] = "parallel"
        f.apply(f.prepare)
        work = f.root / "worker" if parallel else f.main
        f.apply(f.start(work, *(["--branch", "task"] if parallel else [])))
        for key, value in (("user.name", "Test"), ("user.email", "test@example.invalid"),
                           ("commit.gpgsign", "false")):
            f.git(f.main, "config", key, value)
        (work / "01").write_text(content)
        f.git(work, "add", "01")
        f.git(work, "commit", "-qm", "task")
        f.call("update", f.feature, "01", "--worker", "w", "--from", "claimed",
               "--to", "implemented", *test_ownership.version(f.ticket))
        commit = f.git(work, "rev-parse", "HEAD")
        head = f.base if parallel else commit
        self.request = dict(run="r", workspace=str(f.main), base=head, commit=commit,
                            expected_head=head, self_check="unit passed")
        claim = yaml.safe_load(f.ticket.read_text().split("---")[1])["claim"]
        ticket = [f.ticket.stat().st_ino, f.ticket.stat().st_mtime_ns, test_ownership.version(f.ticket)[3]]
        self.grant = dict(ticket=ticket, issue="01", claim=claim["signature"], commit=commit, expected_head=head,
                          self_check="unit passed", target="main", source=str(work),
                          scope="approved complete change for 01", writers=["w", "helper"],
                          returned=["w", "helper"], checks=["diff-check"], sync={})
        deploy = f.root / "host"
        scripts = deploy / "skills/sdd/scripts"
        shutil.copytree(test_ownership.CLI.parent, scripts)
        (deploy / "modules").symlink_to(test_ownership.CLI.parents[3] / "modules")
        key = sha256(os.fsencode(f.main)).hexdigest()
        self.home = f.root / "account"
        folder = self.home / ".sdd-host" / key
        for directory in (self.home, folder.parent, folder):
            directory.mkdir(mode=0o700)
        self.proof = folder / "landing.json"
        # Replace only the OS account lookup in the disposable CLI process.
        self.cli = deploy / "run.py"
        self.cli.write_text(f"""import pwd, runpy, types
pwd.getpwuid = lambda uid: types.SimpleNamespace(pw_dir={str(self.home)!r})
runpy.run_path({str(scripts / 'sdd.py')!r}, run_name="__main__")
""")

    def invoke(self, apply=False, fail=False):
        f = self.fixture
        result = subprocess.run([sys.executable, "-I", "-B", self.cli, "integrate", f.feature,
                                 self.grant["issue"], *(["--apply"] if apply else [])],
                                input=json.dumps(self.request), text=True, capture_output=True,
                                env=dict(os.environ, HOME=str(f.main), SDD_TOKEN=f.token))
        self.assertEqual(result.returncode, int(fail), result.stdout + result.stderr)
        return json.loads(result.stdout)

    def preview(self):
        self.proof.touch(mode=0o600)
        self.proof.write_text(json.dumps(self.grant))
        plan = self.invoke()
        self.request.update(plan["ticket_version"], revision=plan["revision"],
                            authorized=True, host_confirmed=True)

    def test_serial_then_parallel_to_acceptance(self):
        self.prepare()
        f = self.fixture
        self.preview()
        first = self.invoke(True)["candidate"]
        second = test_ownership.Ownership.ticket(f, "02", ["01"])
        work = f.root / "worker"
        f.apply(["start", f.feature, "02", "--run", "r", "--worker", "w", "--branch", "task",
                 "--workspace", work, "--base", first, "--evidence", "evidence/base.txt"])
        (work / "02").write_text("next\n")
        f.git(work, "add", "02")
        f.git(work, "commit", "-qm", "next")
        f.call("update", f.feature, "02", "--worker", "w", "--from", "claimed",
               "--to", "implemented", *test_ownership.version(second))
        commit = f.git(work, "rev-parse", "HEAD")
        trial = f.root / "trial"
        f.git(f.main, "worktree", "add", "-qb", "trial", trial)
        claim = yaml.safe_load(second.read_text().split("---")[1])["claim"]
        self.grant.update(issue="02", claim=claim["signature"], commit=commit,
                          ticket=[second.stat().st_ino, second.stat().st_mtime_ns, test_ownership.version(second)[3]],
                          source=str(work), trial=str(trial), branch="trial", scope="approved change for 02",
                          tree=f.git(work, "rev-parse", "HEAD^{tree}"))
        self.request = dict(run="r", workspace=str(f.main), base=first, commit=commit,
                            expected_head=first, self_check="unit passed")
        self.preview()
        head = self.invoke(True)["candidate"]
        self.assert_acceptance({"01": first, "02": head}, {"01": f.ticket, "02": second})

    def assert_acceptance(self, heads, paths):
        from types import SimpleNamespace
        from unittest.mock import patch
        from scripts.lib import startup
        from scripts.lib.acceptance import requirements_digest

        f = self.fixture
        head = heads["02"]
        context = dict(commands="test", environment="ci", published_issues=list(paths),
                       complex_parallel=True, main="main", implementers=["w"], verifier="qa", impact="diff")
        record = dict(format_version=1, version=head, dirty="clean", environment="ci",
                      commands="test", standards="pass", behavior="pass", verdict="pass")
        for key, path in paths.items():
            row = dict(record, requirements=requirements_digest(f.feature, key), results=["works"])
            path.write_text(path.read_text().replace("[ ]", "[x]") +
                            "\n```yaml\n" + yaml.safe_dump(row) + "```\n")
        report = f.feature / "evidence/acceptance.md"
        report.write_text("```yaml\n" + yaml.safe_dump(dict(
            record, requirements=requirements_digest(f.feature), verifier="qa",
            impact_analysis="diff", results={key: "works" for key in paths})) + "```\n")
        proof = f.feature / "evidence/replay.txt"
        proof.write_text("isolated replay")
        ref = {"evidence/replay.txt": sha256(proof.read_bytes()).hexdigest()}
        consumers = {k: ["complete"] for k in ("F01", "F02", "F03", "F04", "F05", "F06", "R06")}
        facts = dict(candidate=head, published_issues=list(paths), evidence="round",
                     verification=dict(ok=True, phase="verified", candidate=head, tickets=heads,
                                       targets=["development"], gaps=[], tree=str(f.main), scope={k: k for k in paths},
                                       reviews={"high": "not_applicable"},
                                       checks=[dict(identity="unit", status="passed")]),
                     tickets={key: dict(candidate=head, review="pass", high_risk=False,
                                         results=["works"], checks=["unit"]) for key in paths},
                     overall=dict(candidate=head, review="pass", coverage=list(paths),
                                  reviewer="reviewer", verifier="qa", verdict="pass", gaps=[]),
                     consumers=consumers, compatibility=dict(
                         candidate=head, auditor="audit", legacy_calls=[], gaps=[],
                         migration={k: {"complete": ref} for k in consumers},
                         signature=ref, recovery=ref, upgrade=ref, installation=ref, history=ref))
        data = dict(run="r", workspace=str(f.main), base=head, candidate=head,
                    published_issues=list(paths), evidence="round", targets=["development"])
        args = SimpleNamespace(operation="complete", feature=f.feature, root=None, apply=False)
        with patch.dict(os.environ, SDD_TOKEN=f.token, SDD_ACCEPTANCE_CONTEXT=json.dumps(context)), \
                patch.object(startup, "COMPLETION_POLICY", lambda *_: facts):
            original = paths["02"].read_text()
            paths["02"].write_text(original.replace("unit passed", "tampered"))
            with self.assertRaisesRegex(ValueError, "集成记录失效"):
                startup.review(args, data.copy())
            paths["02"].write_text(original)
            plan = startup.review(args, data.copy())
            self.assertEqual(plan["ready"], list(paths), plan)
            args.apply = True
            result = startup.review(args, dict(data, authorized=True, host_confirmed=True,
                                               revision=plan["revision"]))
            self.assertEqual(result["resolved"], list(paths))
            self.assertEqual(result["acceptance"], "completed", result)
            self.assertEqual(result["delivery"], "pending")

    def test_only_private_workspace_grant_is_trusted(self):
        self.prepare()
        self.preview()
        for path, mode in ((self.proof, 0o644), (self.proof.parent, 0o750),
                           (self.proof.parent.parent, 0o770), (self.home, 0o777)):
            with self.subTest(path=path):
                path.chmod(mode)
                self.assertIn("权限不可信", str(self.invoke(fail=True)))
                path.chmod(0o600 if path == self.proof else 0o700)
        other = self.proof.parent.with_name("0" * 64)
        self.proof.parent.rename(other)
        plan = self.invoke()
        self.request.update(plan["ticket_version"], revision=plan["revision"])
        self.assertIn("缺少宿主授权", str(self.invoke(True, fail=True)))
        self.proof.parent.symlink_to(other)
        self.assertIn("路径无效", str(self.invoke(fail=True)))

    def test_serial(self):
        self.prepare()
        self.preview()
        self.assertIn("integrated", self.invoke(True)["completed"])
        self.assertIn("diff-check", self.fixture.ticket.read_text())

    def prepare_cross(self):
        self.prepare(parallel=True)
        f = self.fixture
        trial = f.root / "trial"
        f.git(f.main, "worktree", "add", "-qb", "trial", trial)
        self.grant.update(trial=str(trial), branch="trial",
                          tree=f.git(f.main, "rev-parse", self.request["commit"] + "^{tree}"))
        return trial

    def test_cross(self):
        trial = self.prepare_cross()
        f = self.fixture
        self.preview()
        result = self.invoke(True)
        self.assertIn("integrated", result["completed"])
        self.assertEqual(result["candidate"], f.git(trial, "rev-parse", "HEAD"))
        self.assertEqual(result["candidate"], f.git(f.main, "rev-parse", "HEAD"))

    def test_cross_read_only_and_revoked_grant(self):
        self.prepare_cross()
        f = self.fixture
        version = test_ownership.version(f.ticket)
        self.preview()
        approved = self.request
        self.request = dict(run="r", workspace=str(f.main), base=f.base)
        self.assertIn("implemented", self.invoke()["completed"])
        self.request = approved
        self.proof.chmod(0o666)
        self.assertIn("权限不可信", str(self.invoke(True, fail=True)))
        self.proof.rename(self.proof.with_suffix(".withdrawn"))
        self.assertIn("缺少宿主授权", str(self.invoke(True, fail=True)))
        self.assertEqual(f.git(f.main, "rev-parse", "HEAD"), f.base)
        self.assertEqual(version, test_ownership.version(f.ticket))

    def test_unapproved_candidate_stops_before_fast_forward(self):
        self.prepare_cross()
        f = self.fixture
        self.grant["tree"] = f.git(f.main, "rev-parse", "HEAD^{tree}")
        version = test_ownership.version(f.ticket)
        self.preview()
        self.assertIn("净差异未经批准", str(self.invoke(True, fail=True)))
        from scripts.lib.recovery.baseline import signed_record

        report, = f.feature.glob(".sdd-failure-*")
        failure = json.loads(report.read_bytes())
        self.assertTrue(signed_record(f.token, "failure:01", failure))
        self.assertFalse(signed_record(f.token, "failure:01", dict(failure, output="forged")))
        self.assertEqual(f.git(f.main, "rev-parse", "HEAD"), f.base)
        self.assertEqual(version, test_ownership.version(f.ticket))

    def test_scope_and_handback_cannot_be_supplied_by_caller(self):
        self.prepare()
        version = test_ownership.version(self.fixture.ticket)
        self.request.update(authorized=True, host_confirmed=True)
        plan = self.invoke()
        self.request.update(plan["ticket_version"], revision=plan["revision"])
        self.assertIn("缺少宿主授权", str(self.invoke(True, fail=True)))
        for fields in (dict(commit="0" * 40), dict(returned=["w"]), dict(scope=""),
                       dict(checks=[]), dict(checks=["touch marker"]), dict(self_check="other")):
            self.proof.touch(mode=0o600)
            self.proof.write_text(json.dumps(dict(self.grant, **fields)))
            self.invoke(fail=True)
        self.preview()
        self.request["checks"] = ["touch marker"]
        self.assertIn("未知字段", str(self.invoke(True, fail=True)))
        self.request.pop("checks")
        self.proof.write_bytes(self.proof.read_bytes())
        self.assertIn("预览版本", str(self.invoke(True, fail=True)))
        self.assertEqual(version, test_ownership.version(self.fixture.ticket))

    def test_failed_check_preserves_ticket(self):
        self.prepare(content="bad  \n")
        version = test_ownership.version(self.fixture.ticket)
        self.preview()
        self.invoke(True, fail=True)
        self.assertEqual(version, test_ownership.version(self.fixture.ticket))

    def gate_fixture(self, methods):
        self.prepare()
        f = self.fixture
        gate = f.main / "agent/dev/testing/regression.py"
        gate.parent.mkdir(parents=True)
        gate.write_text("class Gate:\n    def __init__(self, root): self.root = root\n" + methods)
        f.git(f.main, "add", gate)
        f.git(f.main, "commit", "-qm", "gate")
        head = f.git(f.main, "rev-parse", "HEAD")
        self.request.update(base=head, expected_head=head, commit=head)
        self.grant.update(expected_head=head, commit=head)
        self.grant["checks"].append("preflight")
        self.preview()

    def test_landing_records_dispatched_gate_and_coverage(self):
        for methods, command, coverage in (
            ("    def preflight(self, base): pass\n", "Gate.preflight", "full"),
            ("    def ticket_preflight(self, base): return 'affected'\n"
             "    def preflight(self, base): raise AssertionError()\n", "Gate.ticket_preflight", "affected"),
            ("    def ticket_preflight(self, base): return 'full'\n"
             "    def preflight(self, base): pass\n", "Gate.ticket_preflight", "full"),
        ):
            with self.subTest(command=command, coverage=coverage):
                self.gate_fixture(methods)
                self.invoke(True)
                line = next(line for line in self.fixture.ticket.read_text().splitlines()
                            if line.startswith("SDD-Integration-v1 "))
                diff, gate = json.loads(line.split(" ", 1)[1])["review"]["checks"]
                self.assertEqual("diff-check", diff["command"])
                self.assertEqual((command, coverage, "pass"),
                                 (gate["command"], gate["coverage"], gate["result"]))

    def test_invalid_ticket_coverage_never_registers(self):
        self.gate_fixture("    def ticket_preflight(self, base):\n"
                          "        import json\n"
                          "        return json.loads((self.root / '.git/result').read_text())\n"
                          "    def preflight(self, base): pass\n")
        version = test_ownership.version(self.fixture.ticket)
        for value in (None, "unknown", "", True, False, 0, ["full"], "affected\n"):
            with self.subTest(value=value):
                (self.fixture.main / ".git/result").write_text(json.dumps(value))
                error = str(self.invoke(True, fail=True))
                self.assertIn("Gate.ticket_preflight", error)
                self.assertEqual(version, test_ownership.version(self.fixture.ticket))
                self.assertNotIn("SDD-Integration-v1 ", self.fixture.ticket.read_text())

    def test_failed_ticket_gate_never_retries_legacy_or_registers(self):
        self.gate_fixture("    def ticket_preflight(self, base): raise ValueError('broken consumer')\n"
                          "    def preflight(self, base): pass\n")
        version = test_ownership.version(self.fixture.ticket)
        result = str(self.invoke(True, fail=True))
        self.assertIn("Gate.ticket_preflight", result)
        self.assertIn("broken consumer", result)
        self.assertEqual(version, test_ownership.version(self.fixture.ticket))

    def test_project_preflight_is_mandatory_and_receives_no_lease(self):
        self.prepare()
        f = self.fixture
        gate = f.main / "agent/dev/testing/regression.py"
        gate.parent.mkdir(parents=True)
        gate.write_text("""import os
class Gate:
    def __init__(self, root):
        self.root = root
    def preflight(self, base):
        assert 'SDD_TOKEN' not in os.environ
        raise ValueError('project rejected ' + base)
""")
        f.git(f.main, "add", gate)
        f.git(f.main, "commit", "-qm", "add gate")
        head = f.git(f.main, "rev-parse", "HEAD")
        self.request.update(base=head, expected_head=head, commit=head)
        self.grant.update(expected_head=head, commit=head)
        self.proof.touch(mode=0o600)
        self.proof.write_text(json.dumps(self.grant))
        self.assertIn("项目必检", str(self.invoke(fail=True)))
        self.grant["checks"].append("preflight")
        self.preview()
        self.assertIn("project rejected " + f.base, str(self.invoke(True, fail=True)))

    def test_new_preview_cannot_reauthorize_replaced_ticket(self):
        self.prepare()
        self.preview()
        path = self.fixture.ticket
        path.write_bytes(path.read_bytes())
        self.assertIn("宿主未批准", str(self.invoke(fail=True)))
