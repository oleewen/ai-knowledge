"""Exercise the distributed CLI in a separate host deployment and disposable Git repos."""
import json
import os
import shutil
import subprocess
import sys
import unittest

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
        self.cli = scripts / "sdd.py"
        self.proof = deploy / "approval.json"
        policy = scripts / "lib/landing_host.py"
        policy.write_text(policy.read_text().replace(
            "APPROVAL = None", f"APPROVAL = Path({str(self.proof)!r})"))

    def invoke(self, apply=False, fail=False):
        f = self.fixture
        result = subprocess.run([sys.executable, "-I", "-B", self.cli, "integrate", f.feature,
                                 "01", *(["--apply"] if apply else [])],
                                input=json.dumps(self.request), text=True, capture_output=True,
                                env=dict(os.environ, SDD_TOKEN=f.token))
        self.assertEqual(result.returncode, int(fail), result.stdout + result.stderr)
        return json.loads(result.stdout)

    def preview(self):
        self.proof.write_text(json.dumps(self.grant))
        plan = self.invoke()
        self.request.update(plan["ticket_version"], revision=plan["revision"],
                            authorized=True, host_confirmed=True)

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

    def test_unapproved_candidate_stops_before_fast_forward(self):
        self.prepare_cross()
        f = self.fixture
        self.grant["tree"] = f.git(f.main, "rev-parse", "HEAD^{tree}")
        version = test_ownership.version(f.ticket)
        self.preview()
        self.assertIn("净差异未经批准", str(self.invoke(True, fail=True)))
        self.assertEqual(f.git(f.main, "rev-parse", "HEAD"), f.base)
        self.assertEqual(version, test_ownership.version(f.ticket))

    def test_scope_and_handback_cannot_be_supplied_by_caller(self):
        self.prepare()
        version = test_ownership.version(self.fixture.ticket)
        self.request.update(authorized=True, host_confirmed=True)
        self.assertIn("缺少宿主授权", str(self.invoke(fail=True)))
        for fields in (dict(commit="0" * 40), dict(returned=["w"]), dict(scope=""),
                       dict(checks=[]), dict(checks=["touch marker"]), dict(self_check="other")):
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
