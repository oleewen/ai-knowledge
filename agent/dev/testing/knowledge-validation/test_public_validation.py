import hashlib
import json
import os
import shutil
import subprocess
import sys

from pathlib import Path

from validation_fixture import BASH, ROOT, ValidationCase

AGENT = ROOT / 'agent'
CLI = AGENT / "dev/tooling/tools/validate-knowledge.sh"
INSTANCE = 'modules/knowledge/instance/cli/scripts'
ONTOLOGY = 'modules/knowledge/ontology/cli/scripts'


class PublicValidation(ValidationCase):
    def snapshot(self):
        return {p: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.repo.rglob('*') if p.is_file()}

    def test_validation(self):
        path = self.valid()
        for valid in (True, False):
            if not valid:
                path.write_text('---\ninvalid: [\n---\n')
            before = self.snapshot()
            results = []
            for entry in (CLI, AGENT / INSTANCE / CLI.name):
                run = subprocess.run([BASH, entry, '--json'], cwd=self.repo,
                                     text=True, capture_output=True)
                self.assertTrue(run.stdout, run.stderr)
                report = json.loads(run.stdout)
                self.assertEqual(self.snapshot(), before)
                results.append((run.returncode, report['status'], report['checks']))
            self.assertEqual(*results)
            self.assertEqual(results[0][0] == 1, not valid)

    def installed(self):
        import yaml
        store = self.base / 'store'
        for manifest in (AGENT / 'modules').rglob('manifest.yaml'):
            package = manifest.parent
            if 'tests' in package.parts:
                continue
            spec = yaml.safe_load(manifest.read_text())
            for rel in spec.get('distribution', {}).get('include', []):
                src = package / rel
                dst = store / src.relative_to(AGENT)
                dst.parent.mkdir(parents=True, exist_ok=True)
                if src.is_dir():
                    shutil.copytree(src, dst, dirs_exist_ok=True)
                else:
                    shutil.copy2(src, dst)
        return store

    def test_evidence(self):
        store = self.installed()
        env = dict(os.environ, TMPDIR=str(self.base))
        directory = subprocess.check_output([
            sys.executable, '-B', '-c',
            'from modules.knowledge.federation.operations import evidence_store_dir; '
            'import sys; print(evidence_store_dir(sys.argv[1]))', self.doc,
        ], cwd=store, text=True, env=env)
        record = Path(directory.strip()) / 'broken.md'
        record.parent.mkdir(parents=True)
        record.write_text('损坏的记录')
        before = self.snapshot()
        run = subprocess.run([sys.executable, '-B', '-c',
                              'from knowledge_validation.evidence import scan; '
                              'import sys,json; print(json.dumps(scan(sys.argv[1])))', self.doc],
                             cwd=store / INSTANCE, env=env, text=True, capture_output=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        issue, = json.loads(run.stdout)['issues']
        self.assertEqual(issue['status'], 'UNVERIFIED')
        self.assertEqual(issue['path'], str(record))
        self.assertEqual(record.read_text(), '损坏的记录')
        self.assertEqual(before, self.snapshot())

    def test_installed_rules(self):
        self.valid()
        store = self.installed()
        before = self.snapshot()
        run = subprocess.run([BASH, store / INSTANCE / CLI.name, '--json'],
                             cwd=self.repo, capture_output=True, text=True)
        self.assertTrue(run.stdout, run.stderr)
        report = json.loads(run.stdout)
        self.assertEqual(run.returncode, 2, run.stdout)
        schema = store / 'modules/knowledge/ontology/model/schemas/schema.json'
        self.assertIn(str(schema), report['context']['rules']['files'])
        self.assertEqual(before, self.snapshot())

    def test_ontology(self):
        store = self.installed()
        entity = self.valid()
        entity.write_text(entity.read_text().replace("hierarchy: VC", "hierarchy: VC\nresponsibility_org: 交易中心"))
        domain_schema = self.doc / 'ontology' / 'schema.json'
        domain_schema.parent.mkdir(parents=True, exist_ok=True)
        initialized = subprocess.run([
            sys.executable, '-B', AGENT / 'modules/knowledge/ontology/cli/scripts/knowledge_ontology.py',
            'schema', 'init', '--domain', domain_schema, '--repo-dir', 'repo', '--yes', '--json',
        ], cwd=AGENT.parent, env={**os.environ, 'PYTHONPATH': str(AGENT)},
           capture_output=True, text=True)
        self.assertEqual(initialized.returncode, 0, initialized.stderr + initialized.stdout)
        before = self.snapshot()
        run = subprocess.run([sys.executable, '-B', store / ONTOLOGY / 'validate.py',
                              '--docs-dir', self.doc, '--perspective', 'business', '--json'],
                             cwd=self.repo, text=True, capture_output=True)
        self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
        self.assertEqual(json.loads(run.stdout)['status'], 'PASS')
        self.assertEqual(before, self.snapshot())

    def test_missing_export(self):
        store = self.installed()
        tools = store / 'scripts/tools'
        tools.mkdir(parents=True)
        for name in ('validate-knowledge.sh', 'validate-ontology.sh', 'knowledge-evidence.py'):
            shutil.copy2(CLI.parent / name, tools / name)
        for name, package in [('validate-knowledge.sh', INSTANCE),
                              ('validate-ontology.sh', ONTOLOGY),
                              ('knowledge-evidence.py', INSTANCE)]:
            entry = store / package / name
            self.assertTrue(entry.is_file(), entry)
            entry.rename(entry.with_suffix('.absent'))
            runner = sys.executable if name.endswith('.py') else BASH
            run = subprocess.run([runner, tools / name], cwd=self.repo,
                                 text=True, capture_output=True)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn('missing required export', run.stderr)
            self.assertIn(name, run.stderr)

    def test_upgrade_export(self):
        import yaml
        store = self.installed()
        package = (store / INSTANCE).parent
        exports = yaml.safe_load((package / 'manifest.yaml').read_text())['exports']
        self.assertTrue((package / exports['upgrade']).is_file())
        subprocess.run([sys.executable, '-B', '-c',
                        'from knowledge_validation.upgrade import check; assert callable(check)'],
                       cwd=store / INSTANCE, check=True)
