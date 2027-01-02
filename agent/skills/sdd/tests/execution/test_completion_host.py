"""Run an isolated installation with independent E08/E10 evidence."""
import json
import os
import shutil
import subprocess
import sys
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import yaml

from execution import test_completion, test_ownership, test_verify
from scripts.lib.acceptance import requirements_digest
from scripts.lib.review import review_basis
from scripts.lib.tickets import Snapshot


class Host(unittest.TestCase):
    def test_launcher_rejects_host_workspace(self):
        from agent.dev.testing import completion_reader

        launcher = Path(completion_reader.__file__).resolve()
        agent = launcher.parents[2]
        for cwd in (agent / "dev", agent / "modules", agent.parent / "examples", agent.parent):
            with self.subTest(cwd=cwd):
                result = subprocess.run([sys.executable, "-I", "-B", launcher, "status", "--help"],
                                        cwd=cwd, capture_output=True, text=True)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("独立于候选工作区", result.stderr)

    def test_launcher_accepts_scripts_markdown(self):
        from agent.dev.testing import completion_reader

        reader = Path(completion_reader.__file__).resolve()
        source = reader.parents[2]
        with TemporaryDirectory() as folder:
            host = Path(folder) / "host"
            workspace = Path(folder) / "candidate"
            workspace.mkdir()
            launcher = host / reader.relative_to(source)
            launcher.parent.mkdir(parents=True)
            shutil.copy2(reader, launcher)
            shutil.copy2(reader.with_name("regression.py"), launcher.parent)
            scripts = Path("skills/sdd/scripts")
            shutil.copytree(source / scripts, host / scripts)
            (host / "modules").symlink_to(source / "modules")
            (host / "scripts.md").touch()
            result = subprocess.run([sys.executable, "-I", "-B", launcher, "status", "--help"],
                                    cwd=workspace, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_launcher_rejects_candidate_links_before_import(self):
        from agent.dev.testing import completion_reader

        reader = Path(completion_reader.__file__).resolve()
        source = reader.parents[2]
        testing = reader.parent.relative_to(source)
        scripts = Path("skills/sdd/scripts")
        for entry in (testing / "regression.py", testing / "receipt.py", testing / "repository",
                      Path("scripts"), scripts / "api.py", scripts / "lib/cli.py",
                      scripts / "lib/completion_host.py"):
            with self.subTest(entry=entry), TemporaryDirectory() as folder:
                host = Path(folder) / "host"
                workspace = Path(folder) / "candidate"
                workspace.mkdir()
                launcher = host / reader.relative_to(source)
                launcher.parent.mkdir(parents=True)
                shutil.copy2(reader, launcher)
                for name in ("regression.py", "receipt.py"):
                    shutil.copy2(reader.with_name(name), launcher.parent)
                shutil.copytree(reader.with_name("repository"), launcher.parent / "repository")
                shutil.copytree(source / scripts, host / scripts)
                (host / "modules").symlink_to(source / "modules")
                target = host / entry
                if entry == Path("scripts"):
                    target.mkdir()
                    (target / "__init__.py").write_text("from pathlib import Path\nPath('executed').touch()\n")
                candidate = target.rename(workspace / target.name)
                target.symlink_to(candidate)
                marker = workspace / "executed"
                if candidate.is_file():
                    candidate.write_text("from pathlib import Path\nPath('executed').touch()\n")
                result = subprocess.run([sys.executable, "-I", "-B", launcher, "status", "--help"],
                                        cwd=workspace, capture_output=True, text=True)
                self.assertFalse(marker.exists(), entry)
                self.assertEqual(result.returncode, 1)
                self.assertIn("可信部署路径", result.stderr)

    def command(self, *args, data=None, fail=False, cwd=None):
        f = self.fixture
        result = subprocess.run([sys.executable, "-I", "-B", self.cli, *args],
                                cwd=cwd or f.main, env=dict(os.environ, HOME=str(f.main), SDD_TOKEN=f.token),
                                input=json.dumps(data), capture_output=True, text=True)
        self.assertEqual(result.returncode, int(fail), result.stdout + result.stderr)
        return json.loads(result.stdout)

    def land(self, key, path):
        f = self.fixture
        claim = yaml.safe_load(path.read_text().split("---")[1])["claim"]
        ticket = [path.stat().st_ino, path.stat().st_mtime_ns, test_ownership.version(path)[3]]
        inputs = dict(commit=f.head, expected_head=f.head, self_check="unit passed")
        grant = dict(ticket=ticket, issue=key, claim=claim["signature"], target="serial",
                     source=str(f.main), scope="all", writers=["w", "helper"], returned=["w", "helper"],
                     checks=["diff-check", "preflight"], sync={}, **inputs)
        self.landing.write_text(json.dumps(grant))
        self.authorities[key] = sha256(self.landing.read_bytes()).hexdigest()
        request = dict(run="r", workspace=str(f.main), base=f.head, **inputs)
        preview = self.command("integrate", f.feature, key, data=request)
        request.update(preview["ticket_version"], revision=preview["revision"], authorized=True, host_confirmed=True)
        result = self.command("integrate", f.feature, key, "--apply", data=request)
        self.assertIn("integrated", result["completed"])

    def setup_host(self, regression=False, single=False):
        f = self.fixture = test_completion.Completion()
        f.setUp()
        self.addCleanup(f.doCleanups)
        project = test_verify.Verify()
        project.root, project.data = f.main, {}
        from agent.dev.testing.tests.test_regression import TinyCheckout
        TinyCheckout.setUp(self)
        # Local interpreter caches are not part of the isolated Git candidate.
        shutil.copytree(self.repo / "agent", f.main / "agent",
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache"))
        (f.main / ".gitignore").write_text("/.agent-regression/\n")
        project.git("add", "agent", ".gitignore")
        f.base = project.commit("origin")
        f.prepare[f.prepare.index("--base") + 1] = f.base
        deploy = f.root / "host"
        scripts = deploy / "skills/sdd/scripts"
        shutil.copytree(test_ownership.CLI.parent, scripts)
        (deploy / "modules").symlink_to(test_ownership.CLI.parents[3] / "modules")
        home = f.root / "account"
        folder = home / ".sdd-host" / sha256(os.fsencode(f.main)).hexdigest()
        for directory in (home, folder.parent, folder):
            directory.mkdir(mode=0o700)
        self.path = folder / "completion.json"
        self.authorities = {}
        self.landing = folder / "landing.json"
        self.landing.touch(mode=0o600)
        # The pinned E05-host still needs an installation-specific landing path.
        policy = scripts / "lib/landing_host.py"
        source = policy.read_text()
        if "APPROVAL = None" in source:
            policy.write_text(source.replace("APPROVAL = None", f"APPROVAL = Path({str(self.landing)!r})"))
        # The coordinator owns a separate runtime. The installation has no dev tree.
        host = f.root / "coordinator"
        from agent.dev.testing import completion_reader
        source_dir = Path(completion_reader.__file__).parent
        testing = host / source_dir.relative_to(test_ownership.CLI.parents[3])
        testing.mkdir(parents=True)
        (host / "skills").symlink_to(deploy / "skills")
        for name in ("completion_reader.py", "regression.py", "receipt.py", "reporting.py",
                     "discovery.py", "repository/acceptance.py", "repository/release.py"):
            (testing / name).parent.mkdir(exist_ok=True)
            shutil.copy2(source_dir / name, testing / name)
        self.cli = deploy / "run.py"
        self.cli.write_text(f"""import os, pwd, runpy, sys, types
from pathlib import Path
def drift(event, args):
    if event == "tempfile.mkstemp" and Path(args[0]).parent == Path({str(f.feature / 'issues')!r}):
        os.environ["SDD_UPSTREAM_ROOT"] = {str(f.root / 'missing')!r}
if os.getenv("TEST_DRIFT_AT_WRITE"):
    sys.addaudithook(drift)
pwd.getpwuid = lambda uid: types.SimpleNamespace(pw_dir={str(home)!r})
if sys.argv[1] in ("complete", "status"):
    def guard(event, args):
        if event == "exec" and Path(args[0].co_filename).is_absolute() and Path(args[0].co_filename).resolve().is_relative_to(Path.cwd()):
            raise AssertionError("candidate code executed")
        if event == "subprocess.Popen" and Path(args[0]).name in ("bash", "sh", "run.sh"):
            raise AssertionError("candidate runner invoked")
    sys.addaudithook(guard)
    runpy.run_path({str(testing / 'completion_reader.py')!r}, run_name="__main__")
else:
    runpy.run_path({str(scripts / 'sdd.py')!r}, run_name="__main__")
""")
        f.prepare_host(self.land, single=single)
        if regression:
            f.data["targets"] = ["regression"]
        if regression or single:
            f.context["implementers"].append("helper")
        heads = f.facts["verification"]["tickets"]
        first = heads["01"]
        tickets = {"01": dict(base=f.base, before=f.base, candidate=first)}
        scopes = tickets.copy()
        if not single:
            tickets["02"] = dict(base=first, before=first, candidate=f.head)
            scopes = dict(tickets, overall=dict(base=f.base, candidate=f.head))
        plan = dict(base=f.base, tickets=tickets, main="main", implementers=f.context["implementers"],
                    verifier="qa", high_risk=True, interfaces=[])
        f.context.update(review_plan=plan, high_risk=True)
        os.environ["SDD_ACCEPTANCE_CONTEXT"] = json.dumps(f.context)
        reports = {}
        for key, source in scopes.items():
            whole = key == "overall"
            basis = review_basis(f.feature, f.main, issue=None if whole else key, **source)
            rows = [dict(axis=axis, reviewer=key + axis, basis=basis["digest"], units=basis["units"],
                         result="checked", findings=[], gaps=[], verdict="pass")
                    for axis in ("standards", "behavior")]
            reports[key] = rows
            path = (f.feature / "evidence/acceptance.md" if whole else
                    next((f.feature / "issues").glob(key + "*.md")))
            prefix, block = path.read_text().split("```yaml")
            record = yaml.safe_load(block.split("```")[0])
            record.update(review=rows, verifier="qa")
            if single:
                record["impact_analysis"] = "diff"
            if whole:
                record["requirements"] = requirements_digest(f.feature)
            path.write_text(prefix + "```yaml\n" + yaml.safe_dump(record) + "```\n")
        inputs = dict(base=f.base, candidate=f.head, integrated=heads, targets=f.data["targets"],
                      scope={k: k for k in tickets}, blockers=[], required=[], budget=1, busy=0, inputs="ci")
        proof = self.command("review", f.feature, "--verify",
                             data=dict(verification=inputs, plan=plan, reports=reports))
        self.assertEqual(proof["phase"], "verified")
        artifact = f.feature / "evidence/replay.txt"
        artifact.write_text("independent installation and migration audit")
        ref = {"evidence/replay.txt": sha256(artifact.read_bytes()).hexdigest()}
        consumers = {k: ["complete"] for k in ("F01", "F02", "F03", "F04", "F05", "F06", "R06")}
        digest = (sha256(Snapshot(f.feature).get(f.ticket).evidence.encode()).hexdigest()
                  if single else sha256(path.read_bytes()).hexdigest())
        self.grant = dict(feature=str(f.feature), context=f.context, candidate=f.head,
                          evidence="round", published_issues=list(tickets), verification=proof,
                          tickets={k: dict(results=["works"], authority=self.authorities[k],
                                           checks=["smoke"], review=reports[k])
                                   for k in tickets}, consumers=consumers,
                          overall=dict(review=reports["01" if single else "overall"], verifier="qa", verdict="pass",
                                       report=digest),
                          compatibility=dict(candidate=f.head, auditor="audit", legacy_calls=[], gaps=[],
                                             migration={k: {"complete": ref} for k in consumers},
                                             signature=ref, recovery=ref, upgrade=ref, installation=ref, history=ref))

    def publish(self):
        self.path.touch(mode=0o600)
        self.path.write_text(json.dumps(self.grant))

    def complete(self, revision=None, fail=False):
        f = self.fixture
        data = f.data.copy()
        if revision:
            data.update(revision=revision, authorized=True, host_confirmed=True)
        return self.command("complete", f.feature, *(["--apply"] if revision else []), data=data, fail=fail)

    def test_ticket_workspace_must_match_launch_directory(self):
        self.setup_host(single=True)
        self.publish()
        f = self.fixture
        other = f.root / "other"
        other.mkdir()
        self.command("complete", f.feature, data=f.data, cwd=other, fail=True)

    def test_real_cli(self):
        self.setup_host(regression=True)
        self.publish()
        preview = self.complete()
        self.assertEqual(preview.get("ready"), ["01", "02"], preview)
        f = self.fixture
        index = f.main / ".agent-regression/current.json"
        saved = index.read_bytes()
        incomplete = json.loads(saved)
        del incomplete["inputs"]["repository"]
        index.write_text(json.dumps(incomplete))
        self.complete(preview["revision"], fail=True)
        self.complete(fail=True)
        index.write_bytes(saved)
        preview = self.complete()
        versions = {p: test_ownership.version(p) for p in (f.feature / "issues").glob("*.md")}
        with patch.dict(os.environ, SDD_UPSTREAM_ROOT=str(f.root / "missing")):
            self.complete(preview["revision"], fail=True)
            self.complete(fail=True)
        with patch.dict(os.environ, TEST_DRIFT_AT_WRITE="1"):
            error = self.complete(preview["revision"], fail=True)
            self.assertIn("回归现场", error["errors"][0]["message"])
        self.assertEqual({p: test_ownership.version(p) for p in versions}, versions)
        with patch.dict(os.environ, AGENT_RELEASE_JOBS="7", TEST_JOBS="3"):
            applied = self.complete(preview["revision"])
        self.assertEqual(applied["resolved"], ["01", "02"])
        self.assertEqual(applied["acceptance"], "completed", applied)
        self.assertEqual(self.command("status", self.fixture.feature)["acceptance"], "completed")
        report = (self.fixture.main / ".agent-regression" / self.grant["verification"]["round_id"]
                  / "integration/report.json")
        original = report.read_bytes()
        report.write_bytes(original + b"\n")
        self.assertNotEqual(self.command("status", self.fixture.feature)["acceptance"], "completed")
        report.write_bytes(original)
        index.write_text(json.dumps(incomplete))
        self.assertNotEqual(self.command("status", f.feature)["acceptance"], "completed")
        index.write_bytes(saved)
        with patch.dict(os.environ, SDD_UPSTREAM_ROOT=str(f.root / "missing")):
            self.assertNotEqual(self.command("status", f.feature)["acceptance"], "completed")
        index.write_text(json.dumps(dict(json.loads(saved), round_id="f" * 32)))
        self.assertNotEqual(self.command("status", self.fixture.feature)["acceptance"], "completed")
        index.write_bytes(saved)
        self.assertEqual(self.command("status", self.fixture.feature)["acceptance"], "completed")
        self.grant["overall"]["review"][0]["reviewer"] = "qa"
        self.publish()
        self.assertNotEqual(self.command("status", self.fixture.feature)["acceptance"], "completed")
        self.grant["overall"]["review"][0]["reviewer"] = "different"
        self.publish()
        self.assertNotEqual(self.command("status", self.fixture.feature)["acceptance"], "completed")

    def test_grant_is_external_live_and_required(self):
        self.setup_host()
        f = self.fixture
        stamp = test_ownership.version(f.ticket)
        fake = f.main / ".sdd-host" / self.path.parent.name / "completion.json"
        fake.parent.mkdir(parents=True, mode=0o700)
        with (f.main / ".git/info/exclude").open("a") as exclude:
            exclude.write("\n.sdd-host/\n")
        fake.touch(mode=0o600)
        fake.write_text(json.dumps(self.grant))
        os.environ["SDD_COMPLETION_POLICY"] = str(fake)
        self.complete(fail=True)
        self.path.symlink_to(fake)
        self.complete(fail=True)
        self.path.rename(self.path.with_suffix(".link"))
        self.publish()
        self.path.chmod(0o600)
        self.command("complete", f.feature, data=dict(f.data, verification=self.grant["verification"]), fail=True)
        self.complete(fail=True)  # E05 handback also names helper.
        self.grant["context"]["implementers"].append("helper")
        self.publish()
        os.environ["SDD_ACCEPTANCE_CONTEXT"] = json.dumps(f.context)
        self.grant["tickets"]["01"]["authority"] = "0" * 64
        self.publish()
        self.complete(fail=True)
        self.grant["tickets"]["01"]["authority"] = self.authorities["01"]
        self.publish()
        self.path.chmod(0o644)
        self.complete(fail=True)
        self.path.chmod(0o600)
        self.path.parent.chmod(0o755)
        self.complete(fail=True)
        self.path.parent.chmod(0o700)
        # Git ignores the injected grant, but R03 still fingerprints it.
        self.assertIn("验证现场", self.complete(fail=True)["errors"][0]["message"])
        fake.rename(f.root / "fake.json")
        preview = self.complete()
        self.path.write_bytes(self.path.read_bytes())
        self.complete(preview["revision"], fail=True)
        self.grant["verification"]["reviews"]["gaps"] = ["open"]
        self.publish()
        self.complete(fail=True)
        self.assertEqual(test_ownership.version(f.ticket), stamp)

    def test_single_inline_only(self):
        self.setup_host(single=True)
        self.publish()
        preview = self.complete()
        self.assertEqual(preview["ready"], ["01"], preview)
        result = self.complete(preview["revision"])
        self.assertEqual(result["acceptance"], "completed", result)
        self.assertFalse((self.fixture.feature / "evidence/acceptance.md").exists())
        self.assertEqual(self.command("status", self.fixture.feature)["acceptance"], "completed")

    def test_single_conflicting_report_cannot_resolve(self):
        self.setup_host(single=True)
        self.publish()
        f = self.fixture
        stamp = test_ownership.version(f.ticket)
        (f.feature / "evidence/acceptance.md").write_text("conflict")
        self.assertEqual(self.complete()["ready"], [])
        self.assertEqual(test_ownership.version(f.ticket), stamp)

    def test_resume_and_independent_verdict(self):
        self.setup_host()
        f = self.fixture
        f.context["implementers"].append("helper")
        os.environ["SDD_ACCEPTANCE_CONTEXT"] = json.dumps(f.context)
        second = self.grant["tickets"].pop("02")
        overall = self.grant.pop("overall")
        self.publish()
        first = self.complete(self.complete()["revision"])
        self.assertEqual(first["resolved"], ["01"])
        stamp = test_ownership.version(f.ticket)
        self.grant["tickets"]["02"] = second
        self.publish()
        resumed = self.complete(self.complete()["revision"])
        self.assertEqual(resumed["resolved"], ["02"])
        self.assertEqual(test_ownership.version(f.ticket), stamp)
        self.assertEqual(resumed["acceptance"], "pending")
        self.grant["overall"] = dict(overall, gaps=["unresolved"])
        self.publish()
        self.assertNotEqual(self.command("status", f.feature)["acceptance"], "completed")
        self.grant["overall"] = overall
        self.publish()
        self.assertEqual(self.command("status", f.feature)["acceptance"], "completed")
        self.path.rename(self.path.with_suffix(".withdrawn"))
        self.assertNotEqual(self.command("status", f.feature)["acceptance"], "completed")

    def test_cyclic_authorization_link_fails_as_cli_input(self):
        self.setup_host(single=True)
        self.path.symlink_to(self.path)
        self.assertFalse(self.complete(fail=True)["ok"])
