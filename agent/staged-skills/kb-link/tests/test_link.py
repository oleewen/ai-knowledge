import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/link.py'
sys.path.insert(0, str(SCRIPT.parents[3]))

E = 'KB-11111111-1111-4111-8111-111111111111'
S = 'KB-33333333-3333-4333-8333-333333333333'
A = 'KB-44444444-4444-4444-8444-444444444444'


class LinkSkillTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='kb-link-')
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.home = self.base / 'home'
        self.workspace = self.base / 'workspace'
        (self.home / '.agents').mkdir(parents=True)
        (self.home / '.agents' / 'configs').write_text(
            f'WORK_SPACE={self.workspace}\n', encoding='utf-8')
        self.workspace.mkdir()
        env = patch.dict(os.environ, dict(
            HOME=str(self.home), GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM='1'))
        env.start()
        self.addCleanup(env.stop)
        self.enterprise = self.library('ent', 'enterprise', E)
        self.system = self.library('sys', 'system', S)
        self.application = self.library('app', 'application', A)

    def git(self, repo, *args):
        subprocess.run(['git', '-C', str(repo), *args], check=True,
                       capture_output=True, text=True)

    def library(self, name, layer, identity):
        repo = self.workspace / name
        repo.mkdir()
        self.git(repo, 'init', '-q')
        self.git(repo, 'remote', 'add', 'origin',
                 f'https://example.invalid/org/{name}.git')
        root = repo / 'docs'
        root.mkdir()
        root.joinpath('knowledge.yaml').write_text(
            yaml.safe_dump(dict(schemaVersion='1.0.0', id=identity,
                                name=name, layer=layer)),
            encoding='utf-8')
        return root

    def cli(self, *args, error=None):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), *map(str, args)],
            text=True, capture_output=True)
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def meta(self, root):
        return yaml.safe_load((root / 'knowledge.yaml').read_bytes())

    def test_view_preview_apply_and_single_side(self):
        before = {p: p.read_bytes() for p in self.workspace.rglob('knowledge.yaml')}
        report = self.cli('view', '--doc', self.application)
        self.assertFalse(report['writes'])
        self.assertFalse(report['parent_status']['effective'])
        self.assertEqual(
            before, {p: p.read_bytes() for p in self.workspace.rglob('knowledge.yaml')})

        plan = self.cli('preview', '--action', 'link',
                        '--child', self.application, '--parent', self.system)
        self.assertEqual(plan['writes'], ['child', 'parent'])
        self.cli('apply', '--action', 'link', '--child', self.application,
                 '--parent', self.system, '--approve', 'bad', error='授权')
        self.assertNotIn('parent', self.meta(self.application))
        result = self.cli('apply', '--action', 'link', '--child', self.application,
                          '--parent', self.system, '--approve', plan['approval'])
        self.assertTrue(result['changed'])
        report = self.cli('view', '--doc', self.application)
        self.assertTrue(report['parent_status']['effective'])
        self.assertEqual(self.meta(self.application)['parent']['id'], S)

        single = self.cli('preview', '--action', 'unlink',
                          '--child', self.application, '--parent', self.system,
                          '--side', 'child')
        self.assertEqual(single['writes'], ['child'])
        self.cli('apply', '--action', 'unlink', '--child', self.application,
                 '--parent', self.system, '--side', 'child',
                 '--approve', single['approval'])
        self.assertNotIn('parent', self.meta(self.application))
        self.assertEqual([ref['id'] for ref in self.meta(self.system)['children']], [A])

    def test_reference_only_writes_consumer(self):
        target_before = (self.enterprise / 'knowledge.yaml').read_bytes()
        plan = self.cli('reference-preview', '--action', 'add',
                        '--consumer', self.application, '--target', self.enterprise)
        self.assertEqual(plan['writes'], ['consumer'])
        self.cli('reference-apply', '--action', 'add',
                 '--consumer', self.application, '--target', self.enterprise,
                 '--approve', plan['approval'])
        self.assertEqual(self.meta(self.application)['references'][0]['id'], E)
        self.assertEqual((self.enterprise / 'knowledge.yaml').read_bytes(), target_before)
        remove = self.cli('reference-preview', '--action', 'remove',
                          '--consumer', self.application, '--target', self.enterprise)
        self.cli('reference-apply', '--action', 'remove',
                 '--consumer', self.application, '--target', self.enterprise,
                 '--approve', remove['approval'])
        self.assertNotIn('references', self.meta(self.application))

    def test_package_validation(self):
        from modules.core.development.skills import check_skill
        self.assertEqual(check_skill(SCRIPT.parents[1]), ('skill', 'kb-link'))


if __name__ == '__main__':
    unittest.main()
