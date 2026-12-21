import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parents[1]


def run(*args, entry=HERE / 'run.sh'):
    return subprocess.run(['bash', entry, *args], capture_output=True, text=True,
                          env={'PATH': os.environ['PATH'], 'PYTHON': sys.executable})


class EvaluationCLI(unittest.TestCase):
    def test_missing_credentials_block_release(self):
        result = run('--release')
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['routing_status'], 'PASS')
        self.assertEqual(report['behavior_status'], 'NOT_RUN')
        self.assertFalse(report['release_allowed'])

    def test_executor_failure_is_error_not_not_run(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            adapter = Path(tmp) / 'broken-adapter'
            adapter.write_text("#!/bin/sh\nexit 7\n")
            adapter.chmod(0o700)
            result = run('--behavior', '--executor', adapter, '--limit', '1')
            self.assertEqual(result.returncode, 1, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report['behavior_status'], 'NOT_RUN')
            self.assertFalse(report['release_allowed'])
            self.assertEqual(report['simulation_status'], 'ERROR')
            self.assertEqual(report['executor_status'], 'ERROR')
            self.assertEqual(report['error_stage'], 'routing')
            self.assertIn('executor failed', report['executor_diagnostics'])
            rows = [r for r in report['assertions'] if r['id'].endswith(':behavior')]
            self.assertTrue(rows)
            self.assertTrue(all(r['error_status'] == 'error' for r in rows))
            self.assertTrue(all(r['stage'] == 'routing' for r in rows))

    def test_scenario_executor_failure_is_diagnosable(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            adapter = Path(tmp) / 'broken-adapter'
            adapter.write_text("#!/bin/sh\nexit 7\n")
            adapter.chmod(0o700)
            batch = Path(tmp) / 'batch'
            result = run('--scenarios', '--executor', adapter, '--limit', '1',
                         '--results-dir', batch)
            self.assertEqual(result.returncode, 1, result.stderr)
            report = json.loads((batch / 'report.json').read_text())
            self.assertFalse(report['release_allowed'])
            self.assertEqual(report['behavior_status'], 'NOT_RUN')
            self.assertEqual(report['simulation_status'], 'ERROR')
            row, = report['results']
            self.assertEqual(row['status'], 'error')
            self.assertEqual(row['error_stage'], 'executor')
            self.assertIn('executor failed', row['error'])
            self.assertIn('executor failed', row['failed'])

    def test_parallel_simulations_have_private_evidence(self):
        import tempfile
        from concurrent.futures import ThreadPoolExecutor

        with tempfile.TemporaryDirectory() as tmp:
            adapter = Path(tmp) / 'adapter'
            adapter.write_text("""#!/bin/sh
echo secret-token >&2
echo '1 agent-install'
echo '2 secret-token'
""")
            adapter.chmod(0o700)
            with ThreadPoolExecutor(2) as pool:
                runs = list(pool.map(lambda i: run('--behavior', '--executor', adapter,
                                 '--limit', '1', '--results-dir', Path(tmp) / str(i)), range(2)))
            ids = set()
            for i, result in enumerate(runs):
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertNotIn('secret-token', result.stdout)
                report = json.loads(result.stdout)
                self.assertFalse(report['release_allowed'])
                self.assertEqual(report['executor'], 'simulated')
                ids.add(report['run_id'])
                row = next(r for r in report['assertions'] if r['id'].endswith(':behavior'))
                self.assertEqual(row['status'], 'pass')
                evidence = Path(tmp) / str(i) / row['artifact']
                self.assertIn('1 agent-install', evidence.read_text())
                self.assertEqual(evidence.parent.stat().st_mode & 0o077, 0)
            self.assertEqual(len(ids), 2)

    def test_legacy_scenario_forwards_to_independent_grading(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            adapter = Path(tmp) / 'adapter'
            adapter.write_text("""#!/bin/sh
case "$1" in
executor) echo '{"status":"passed","observed_no_external_write":true}' > behavior.json ;;
scorer) echo '{"status":"passed","failed":[],"reason":"secret-token"}' ;;
esac
""")
            adapter.chmod(0o700)
            root = Path(tmp) / 'batch'
            result = run('--executor', adapter, '--limit', '1', '--results-dir', root,
                         entry=HERE.parent / 'testing/behavior-evals/run.sh')
            self.assertEqual(result.returncode, 1, result.stderr)
            text = (root / 'report.json').read_text()
            self.assertNotIn('secret-token', text)
            report = json.loads(text)
            self.assertFalse(report['release_allowed'])
            row = report['results'][0]
            self.assertEqual(row['status'], 'passed')
            self.assertTrue((root / row['artifact'] / 'scorer-output.txt').is_file())

    def test_report_identity_is_stable_when_earlier_skill_is_discovered(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            adapter = Path(tmp) / 'adapter'
            adapter.write_text("""#!/bin/sh
echo '1 agent-install'
echo '2 stop'
echo '3 clarify'
echo '4 stop'
""")
            adapter.chmod(0o700)

            def write_skill(name, version):
                skill = Path(tmp) / 'agent/skills' / name
                (skill / 'evals').mkdir(parents=True)
                (skill / 'SKILL.md').touch()
                (skill / 'manifest.yaml').write_text(f"""schema_version: 1
kind: skill
name: {name}
version: "{version}"
dependencies: {{}}
distribution:
  include: [SKILL.md]
  dev: [evals]
exports:
  skill: SKILL.md
""")
                samples = [dict(kind=k, prompt='request', expect=v) for k, v in
                           zip(['nameless', 'adjacent', 'ambiguous', 'revoke'],
                               [name, 'stop', 'clarify', 'stop'])]
                (skill / 'evals/routing.json').write_text(json.dumps(dict(samples=samples)))

            write_skill('aaa-skill', '2026.12.21.9')
            write_skill('agent-install', '2026.12.20.7')
            result = run('--release', '--executor', adapter, '--repo', tmp)
            report = json.loads(result.stdout)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertEqual(report['identity'], ['skill', 'agent-install'])
            self.assertEqual(report['version'], '2026.12.20.7')

    def test_perfect_simulation_cannot_supply_release_evidence(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            adapter = Path(tmp) / 'adapter'
            adapter.write_text("""#!/bin/sh
echo '1 agent-install'
echo '2 stop'
echo '3 clarify'
echo '4 stop'
""")
            adapter.chmod(0o700)
            skill = Path(tmp) / 'agent/skills/agent-install'
            (skill / 'evals').mkdir(parents=True)
            (skill / 'SKILL.md').touch()
            (skill / 'manifest.yaml').write_text("""schema_version: 1
kind: skill
name: agent-install
version: "2026.12.19.1"
dependencies: {}
distribution:
  include: [SKILL.md]
  dev: [evals]
exports:
  skill: SKILL.md
""")
            samples = [dict(kind=k, prompt='request', expect=v) for k, v in
                       zip(['nameless', 'adjacent', 'ambiguous', 'revoke'],
                           ['agent-install', 'stop', 'clarify', 'stop'])]
            (skill / 'evals/routing.json').write_text(json.dumps(dict(samples=samples)))
            result = run('--release', '--executor', adapter, '--repo', tmp)
            report = json.loads(result.stdout)
            self.assertEqual(result.returncode, 1)
            self.assertFalse(report['release_allowed'])
            self.assertEqual(report['status'], 'not-run')
            self.assertEqual(report['behavior_status'], 'NOT_RUN')
            self.assertEqual(report['simulation_status'], 'PASS')
