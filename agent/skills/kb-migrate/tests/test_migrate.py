import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/migrate.py'
sys.path.insert(0, str(SCRIPT.parents[3]))
ID = 'KB-11111111-1111-4111-8111-111111111111'


class MigrateSkillTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='kb-migrate-')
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
        self.repo = self.workspace / 'legacy'
        self.repo.mkdir()
        subprocess.run(['git', '-C', str(self.repo), 'init', '-q'], check=True)
        subprocess.run(['git', '-C', str(self.repo), 'remote', 'add', 'origin',
                        'https://example.invalid/org/legacy.git'], check=True)
        self.root = self.repo / 'docs'
        (self.root / 'knowledge').mkdir(parents=True)
        (self.root / 'knowledge/example.md').write_text('# 示例\n', encoding='utf-8')
        (self.repo / '.docsconfig').write_text(
            f'DOC_DIR=docs\nKNOWLEDGE_TYPE=system\nLIBRARY_ID={ID}\nFLAG=keep\n',
            encoding='utf-8')
        (self.root / 'knowledge-links.yaml').write_text(
            yaml.safe_dump({'links': []}), encoding='utf-8')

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

    def test_preview_apply_rollback_and_refusal(self):
        before = (self.root / 'knowledge/example.md').read_bytes()
        plan = self.cli('preview', '--doc', self.root)
        self.assertTrue(plan['writes'])
        self.assertEqual(plan['identity']['id'], ID)
        self.assertFalse((self.root / 'knowledge.yaml').exists())
        self.cli('apply', '--doc', self.root, '--approve', 'bad', error='授权')
        result = self.cli('apply', '--doc', self.root,
                          '--approve', plan['approval'])
        self.assertTrue(result['changed'])
        self.assertEqual((self.root / 'knowledge/example.md').read_bytes(), before)
        self.assertFalse((self.root / 'knowledge-links.yaml').exists())
        self.assertIn('FLAG=keep', (self.repo / '.docsconfig').read_text())
        self.assertEqual(self.cli('preview', '--doc', self.root)['status'],
                         'compatible')
        rolled = self.cli('rollback', '--doc', self.root,
                          '--approve', plan['approval'])
        self.assertEqual(rolled['status'], 'rolled_back')
        self.assertTrue((self.root / 'knowledge-links.yaml').is_file())
        self.assertFalse((self.root / 'knowledge.yaml').exists())

    def test_unknown_format_refuses(self):
        (self.repo / '.docsconfig').unlink()
        self.cli('preview', '--doc', self.root, error='无法识别旧结构')

    def test_package_validation(self):
        from modules.core.development.skills import check_skill
        self.assertEqual(check_skill(SCRIPT.parents[1]), ('skill', 'kb-migrate'))


if __name__ == '__main__':
    unittest.main()
