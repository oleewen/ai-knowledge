"""Fresh CLI processes share one temporary authoritative Feature."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from execution.test_ownership import version

ROOT = Path(__file__).resolve().parents[2]
MODULE = ROOT


class Chain(unittest.TestCase):
    def test_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.replay(Path(tmp).resolve())

    def test_same_worker_serial_commits(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.replay(Path(tmp).resolve(), serial=True)

    def replay(self, root, serial=False):
        feature = root / "spec-chain"
        issues = feature / "issues"
        issues.mkdir(parents=True)
        env = dict(os.environ, SDD_TOKEN="", SDD_ACCEPTANCE_CONTEXT="{}")

        def cli(action, *args, code=0):
            result = subprocess.run(
                [sys.executable, "-B", MODULE / "scripts/sdd.py", action, feature, *args],
                env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, code, result.stdout + result.stderr)
            return json.loads(result.stdout)

        ids = [f"{i:02}" for i in range(1, 3 if serial else 13)]
        for i, key in enumerate(ids):
            (issues / f"{key}-step.md").write_text(
                f'---\nformat_version: 1\nid: "{key}"\ntype: task\nstatus: pending\n'
                f'blocked_by: {json.dumps(ids[max(0, i-1):i])}\n---\n'
                f'# 追加 {key}\n\n## Outcome\n保持顺序\n\n'
                f'## Acceptance Criteria\n- [ ] 顺序追加 {key} 一次\n\n')
        env["SDD_TOKEN"] = cli("acquire", "--workspace", root, "--run", "chain")["token"]
        cli("acquire", "--workspace", root, "--run", "rival", code=1)
        integrated = root / "sequence"
        integrated.write_text("")

        def git(*args):
            return subprocess.check_output(
                ["git", "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
                 "-c", "commit.gpgsign=false", *args], cwd=root, text=True).strip()

        if serial:
            git("init", "-q")
            (root / "user").write_text("staged")
            git("add", "user")
            git("add", "sequence")
            git("commit", "-qm", "base", "--", "sequence")
        for i in range(len(ids)):
            ready = cli("status")["ready"]
            self.assertEqual(ready, [ids[i]])
            request = dict(ready=ready, active=[], candidates={k: [str(root / k)] for k in ready})
            proposal = subprocess.check_output(
                [sys.executable, "-B", ROOT / "scripts/sdd.py", "dispatch"],
                input=json.dumps(request), text=True)
            key, = json.loads(proposal)["batch"]
            ticket = issues / f"{key}-step.md"
            worker = root / ("same" if serial else key)
            worker.mkdir(exist_ok=serial)
            base = hashlib.sha256(integrated.read_bytes()).hexdigest()
            if serial:
                base = git("rev-parse", "HEAD")
            cli("claim", key, "--base", base, "--worker", worker.name, *version(ticket))
            subprocess.run([sys.executable, "-B", "-c",
                            "from pathlib import Path; import sys; "
                            "Path('delta').write_text(Path(sys.argv[1]).read_text().split('# 追加 ')[1][:2])",
                            ticket], cwd=worker, check=True)
            self.assertFalse((worker / ".sdd").exists())

            def advance(old, new):
                cli("update", key, "--worker", worker.name, "--from", old, "--to", new,
                    "--mtime-ns", str(ticket.stat().st_mtime_ns), "--sha256",
                    hashlib.sha256(ticket.read_bytes()).hexdigest())

            advance("claimed", "implemented")
            self.assertEqual(cli("status")["ready"], [])
            with integrated.open("a") as stream:
                print((worker / "delta").read_text(), file=stream)
            self.assertEqual(integrated.read_text().splitlines(), ids[:i+1])
            if serial:
                git("commit", "-qm", key, "--", "sequence")
                self.assertEqual(git("rev-parse", "HEAD^"), base)
                self.assertEqual(git("diff", "--cached", "--name-only"), "user")
                self.assertEqual(git("show", "HEAD:sequence").splitlines(), ids[:i+1])
            digest = subprocess.check_output([
                sys.executable, "-B", "-c",
                "from scripts.api import requirements_digest; from pathlib import Path; "
                "print(requirements_digest(Path.cwd(), '" + key + "'))"],
                cwd=feature, env=dict(env, PYTHONPATH=str(MODULE)), text=True).strip()
            context = dict(version=hashlib.sha256(integrated.read_bytes()).hexdigest(),
                           dirty="clean", environment=sys.version, commands="Chain.test_chain")
            if serial:
                from scripts.api import current_context
                context = current_context(feature, {"commands": self.id()})
                self.assertEqual(context["version"], git("rev-parse", "HEAD"))
            env["SDD_ACCEPTANCE_CONTEXT"] = json.dumps(dict(context, published_issues=ids))
            record = dict(**context, requirements=digest, inputs=str(worker),
                          results=[f"{key} from {base} verified in order"], limitations="fixture",
                          verdict="pass", baseline={}, failures={}, exceptions={}, references={})
            ticket.write_text(ticket.read_text().replace("[ ]", "[x]") +
                              "## Evidence\n```yaml\n" + json.dumps(record) + "\n```\n")
            advance("implemented", "resolved")
            if key == "06":
                cli("release")
                env["SDD_TOKEN"] = cli("acquire", "--workspace", root, "--run", "resume")["token"]
        self.assertEqual(cli("status")["state"], "verifying")
        # Resolved tickets alone cannot authorize delivery of a broken combination.
        report = feature / "evidence/acceptance.md"
        report.parent.mkdir()
        all_requirements = subprocess.check_output([
            sys.executable, "-B", "-c",
            "from scripts.api import requirements_digest; from pathlib import Path; "
            "print(requirements_digest(Path.cwd()))",
        ], cwd=feature, env=dict(env, PYTHONPATH=str(MODULE)), text=True).strip()
        for failures, state in [({"A07": "inside"}, "verifying"), ({}, "completed")]:
            evidence = dict(record, requirements=all_requirements, scope="integrated chain",
                            standards="pass", behavior="pass", failures=failures,
                            format_version=1, results={key: f"{key} integrated" for key in ids},
                            equivalence={key: f"final output retains {key} in original order"
                                         for key in ids[:-1]})
            report.write_text("```yaml\n" + json.dumps(evidence) + "\n```\n")
            result = cli("status")
            self.assertEqual(result["state"], state)
            self.assertEqual(result["ready"], [])
            if failures:
                self.assertIn("A07", str(result["acceptance_errors"]))
        cli("release")
