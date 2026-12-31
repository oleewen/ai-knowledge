import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from uuid import UUID

import yaml

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/init.py'
sys.path.insert(0, str(SCRIPT.parents[3]))


class InitTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve()
        self.git('init', '-q')
        self.root = self.repo / 'docs'
        self.root.mkdir()

    def git(self, *args):
        subprocess.run(['git', *args], cwd=self.repo, check=True)

    def remote(self):
        self.git('remote', 'add', 'upstream', 'https://example.invalid/project.git')

    def cli(self, *args, error=None):
        result = subprocess.run([sys.executable, str(SCRIPT), *args, '--target', str(self.root),
                                 '--name', '业务库', '--layer', 'business'],
                                cwd=self.repo, text=True, capture_output=True)
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn('private-token', result.stdout + result.stderr)
            self.assertIn(error, result.stderr)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_create_requires_remote_and_explicit_approval(self):
        self.cli('preview', error='远端')
        self.remote()
        plan = self.cli('preview')
        self.cli('apply', error='授权')
        self.assertEqual(list(self.root.iterdir()), [])
        self.cli('apply', '--approve', plan['approval'])
        self.assertEqual({p.name for p in self.root.iterdir()}, {'knowledge.yaml', 'README.md'})
        meta = yaml.safe_load((self.root / 'knowledge.yaml').read_bytes())
        identity = meta.pop('id')
        self.assertEqual(identity[:3], 'KB-')
        UUID(identity[3:])
        self.assertEqual(meta, dict(name='业务库', layer='business', schemaVersion='1.0.0'))
        self.assertEqual(self.cli('preview')['files'], [])

    def test_adopt_then_repair_without_rewriting(self):
        self.remote()
        entry = self.root / 'README.md'
        entry.write_bytes(b'# original\r\n')
        body = self.root / 'notes.md'
        body.write_bytes(b'user data')
        plan = self.cli('preview')
        self.assertEqual(plan['risk'], 'adopt')
        body.write_bytes(b'changed')
        self.cli('apply', '--approve', plan['approval'], error='授权')
        self.assertFalse((self.root / 'knowledge.yaml').exists())
        self.cli('apply', '--approve', self.cli('preview')['approval'])
        self.assertEqual(entry.read_bytes(), b'# original\r\n')
        self.assertEqual(body.read_bytes(), b'changed')
        meta = self.root / 'knowledge.yaml'
        original = meta.read_bytes()
        entry.unlink()
        repair = self.cli('preview')
        self.assertEqual(repair['risk'], 'repair')
        self.cli('apply', '--approve', repair['approval'])
        self.assertEqual(meta.read_bytes(), original)
        self.assertTrue(entry.exists())

    def test_legacy_and_interrupted_transactions_stop(self):
        self.remote()
        marker = self.repo / '.docsconfig'
        marker.write_text('LIBRARY_ID=legacy-kb\n')
        self.cli('preview', error='迁移')
        marker.unlink()
        (self.repo / '.filesystem-transaction').mkdir()
        self.cli('preview', error='恢复')
        self.assertEqual(list(self.root.iterdir()), [])

    def test_legacy_identity_blocks_adoption_and_dual_identity_repair(self):
        self.remote()
        legacy = self.root / 'knowledge-links.yaml'
        meta = self.root / 'knowledge.yaml'
        legacy.write_text('self:\n  id: legacy-kb\n')
        self.cli('preview', error='迁移')
        self.assertFalse(meta.exists())
        legacy.unlink()
        self.cli('apply', '--approve', self.cli('preview')['approval'])
        (self.root / 'README.md').unlink()
        token = self.cli('preview')['approval']
        legacy.write_text('self:\n  id: legacy-kb\n')
        self.cli('apply', '--approve', token, error='迁移')
        self.assertFalse((self.root / 'README.md').exists())

    def test_descendant_markers_block_preview_and_previously_approved_apply(self):
        self.remote()
        nested = self.root / 'notes' / 'archive'
        nested.mkdir(parents=True)
        (nested / 'knowledge-links.yaml.example').write_bytes(b'example')
        (self.repo / 'other').mkdir()
        (self.repo / 'other' / '.docsconfig').touch()

        def tree():
            return {p: p.read_bytes() if p.is_file() else None for p in self.root.rglob('*')}

        token = self.cli('preview')['approval']
        for name, error in (('knowledge-links.yaml', '迁移'), ('.docsconfig', '迁移'),
                            ('.kb-upgrade-pending.json', '迁移'), ('.filesystem-transaction', '恢复')):
            with self.subTest(marker=name):
                marker = nested / name
                if name == '.filesystem-transaction':
                    marker.mkdir()
                else:
                    marker.write_bytes(b'original')
                before = tree()
                for command in (('preview',), ('apply', '--approve', token)):
                    with self.subTest(command=command[0]):
                        self.cli(*command, error=error)
                        self.assertEqual(tree(), before)
                if marker.is_dir():
                    marker.rmdir()
                else:
                    marker.unlink()
        self.cli('apply', '--approve', token)
        self.assertEqual((nested / 'knowledge-links.yaml.example').read_bytes(), b'example')

    def test_metadata_conflicts_and_links_stop(self):
        self.remote()
        meta = self.root / 'knowledge.yaml'
        meta.symlink_to(self.repo / 'missing')
        self.cli('preview', error='链接')
        meta.unlink()
        meta.write_text('name: a\nname: b\n')
        self.cli('preview', error='重复')
        meta.unlink()
        self.cli('apply', '--approve', self.cli('preview')['approval'])
        meta.write_text(meta.read_text().replace('business', 'system'))
        self.cli('preview', error='冲突')

    def test_selection_and_scope_are_not_interchangeable(self):
        from modules.knowledge.distribution.lifecycle import select_library
        self.remote()
        first = self.root
        token = self.cli('preview')['approval']
        self.cli('apply', '--approve', token)
        self.root = self.repo / 'second'
        self.cli('apply', '--approve', token, error='授权')
        self.assertFalse(self.root.exists())
        self.cli('apply', '--approve', self.cli('preview')['approval'])
        inner = first / 'notes'
        inner.mkdir()
        self.assertEqual(select_library(inner), first)
        self.assertEqual(select_library(self.root), self.root)
        with self.assertRaisesRegex(ValueError, '歧义'):
            select_library(self.repo)

    def test_references_require_complete_locators(self):
        from modules.knowledge.distribution.lifecycle import read_metadata
        self.remote()
        self.cli('apply', '--approve', self.cli('preview')['approval'])
        meta = self.root / 'knowledge.yaml'
        ref = dict(id='KB-96c0b47d-f48b-4c11-9c00-8bb9dba7cb09', repository='local', directory='other')
        data = dict(read_metadata(self.root), parent=ref, children=[], references=[ref])
        meta.write_text(yaml.safe_dump(data))
        self.assertEqual(read_metadata(self.root), data)
        meta.write_text(yaml.safe_dump(dict(data, references=[{'id': ref['id']}])))
        self.cli('preview', error='引用')

    def test_invalid_local_relations_block_repair_without_disclosing_credentials(self):
        self.remote()
        self.cli('apply', '--approve', self.cli('preview')['approval'])
        entry = self.root / 'README.md'
        entry.unlink()
        meta = self.root / 'knowledge.yaml'
        data = yaml.safe_load(meta.read_bytes())
        ref = dict(id='KB-96c0b47d-f48b-4c11-9c00-8bb9dba7cb09', repository='local', directory='other')
        for repo in ('git@example.invalid:org/kb.git', 'ssh://git@example.invalid:2222/org/kb.git',
                     'https://example.invalid/org/kb.git'):
            meta.write_text(yaml.safe_dump(dict(data, parent=dict(ref, repository=repo))))
            token = self.cli('preview')['approval']
        for change in (dict(id=data['id']), dict(directory=r'C:\docs'), dict(directory='../other'),
                       dict(repository='https://user:private-token@example.invalid/kb'),
                       dict(repository='https://example.invalid/kb?token=private-token'),
                       dict(repository='ssh://git:private-token@example.invalid/kb'),
                       dict(repository='not a repository'), dict(repository='https:///kb')):
            with self.subTest(change=change):
                content = yaml.safe_dump(dict(data, parent={**ref, **change}))
                meta.write_text(content)
                self.cli('preview', error='引用')
                self.cli('apply', '--approve', token, error='引用')
                self.assertFalse(entry.exists())
                self.assertEqual(meta.read_text(), content)

    def test_skill_package(self):
        from modules.core.development.skills import check_skill
        self.assertEqual(check_skill(SCRIPT.parents[1]), ('skill', 'kb-init'))

    def test_nested_creation_and_stale_completed_plan_stop(self):
        self.remote()
        plan = self.cli('preview')
        self.cli('apply', '--approve', plan['approval'])
        self.cli('apply', '--approve', plan['approval'], error='授权')
        self.root = self.root / 'child'
        self.cli('preview', error='嵌套')
        self.assertFalse(self.root.exists())

    def test_current_directory_in_existing_library_selects_its_root(self):
        self.remote()
        self.cli('apply', '--approve', self.cli('preview')['approval'])
        subdir = self.root / 'notes'
        subdir.mkdir()
        result = subprocess.run([sys.executable, str(SCRIPT), 'preview', '--name', '业务库',
                                 '--layer', 'business'], cwd=subdir, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['target'], str(self.root))
