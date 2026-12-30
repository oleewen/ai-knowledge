"""Resolve only disposable repositories; Git's file transport is the only test transport."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from modules.knowledge.distribution import resolution

URL = 'https://example.invalid/team/guide.git'
IDENTITY = 'KB-96c0b47d-f48b-4c11-9c00-8bb9dba7cb09'
OTHER = 'KB-76c0b47d-f48b-4c11-9c00-8bb9dba7cb09'
REF = dict(id=IDENTITY, repository=URL, directory='books/guide')


class ResolutionTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        env = patch.dict(os.environ, dict(HOME=str(self.home), GIT_CONFIG_NOSYSTEM='1',
                                          GIT_ALLOW_PROTOCOL='file', GIT_CONFIG_GLOBAL=os.devnull))
        env.start()
        self.addCleanup(env.stop)
        self.workspace = self.home / 'workspace'
        self.repo = self.workspace / 'group' / 'copy'
        self.repo.mkdir(parents=True)
        self.git(self.repo, 'init', '-q', '-b', 'trunk')
        self.git(self.repo, 'remote', 'add', 'upstream', URL)
        self.root = self.repo / REF['directory']
        self.root.mkdir(parents=True)
        self.metadata = self.root / 'knowledge.yaml'
        self.metadata.write_text(yaml.safe_dump(dict(schemaVersion='1.0.0', id=IDENTITY,
                                                     name='指南', layer='system')))

    def git(self, repo, *args):
        return subprocess.check_output(['git', '-c', 'user.name=test', '-c', 'user.email=test@example.invalid',
                                        *args], cwd=repo, stderr=subprocess.PIPE, text=True).strip()

    def test_rescan_after_move_then_reject_ambiguity_and_wrong_identity(self):
        self.assertEqual(resolution.resolve_library(REF, self.workspace), self.root)
        moved = self.workspace / 'moved'
        self.repo.rename(moved)
        self.assertEqual(resolution.resolve_library(REF, self.workspace), moved / REF['directory'])
        self.repo.mkdir()
        self.git(self.repo, 'init', '-q')
        self.git(self.repo, 'remote', 'add', 'origin', URL)
        self.root.mkdir(parents=True)
        self.metadata.write_bytes((moved / REF['directory'] / 'knowledge.yaml').read_bytes())
        with self.assertRaisesRegex(ValueError, '歧义'):
            resolution.resolve_library(REF, self.workspace)
        self.git(self.repo, 'remote', 'set-url', 'origin', URL + '.other')
        with self.assertRaisesRegex(ValueError, 'ID'):
            resolution.resolve_library(dict(REF, id=OTHER), self.workspace)

    def test_local_is_current_repo_only_and_config_not_environment(self):
        (self.home / '.agents').mkdir()
        (self.home / '.agents/configs').write_text('WORK_SPACE="~/workspace"\n')
        with patch.dict(os.environ, {'WORK_SPACE': str(self.home / 'other')}):
            self.assertEqual(resolution.resolve_library(REF), self.root)
            ref = dict(REF, repository='local')
            self.assertEqual(resolution.resolve_library(ref, current_repo=self.repo), self.root)
            with self.assertRaises(ValueError):
                resolution.resolve_library(ref)

    def test_refuse_escape_links_invalid_remotes_and_unrelated_copies(self):
        (self.repo / 'alias').symlink_to(self.root)
        for directory in ('alias', 'alias/child', '../outside', '.git', '/absolute', 'a//b', 'books/../books/guide'):
            with self.subTest(directory=directory), self.assertRaises(ValueError):
                resolution.resolve_library(dict(REF, directory=directory), self.workspace)
        for remote in ('https://name:private-token@example.invalid/team/guide.git', URL + '?private-token',
                       'file:///tmp/guide', 'ssh://git:private-token@example.invalid/team/guide'):
            with self.assertRaises(ValueError) as caught:
                resolution.resolve_library(dict(REF, repository=remote), self.workspace)
            self.assertNotIn('private-token', str(caught.exception))
        self.git(self.repo, 'remote', 'set-url', 'upstream', URL + '.other')
        (self.workspace / 'link').symlink_to(self.repo)
        with self.assertRaisesRegex(ValueError, '未找到'):
            resolution.resolve_library(REF, self.workspace)

    def make_remote(self):
        source = self.home / 'remote-src'
        source.mkdir()
        self.git(source, 'init', '-q', '-b', 'trunk')
        docs = source / 'docs'
        docs.mkdir()
        (docs / 'knowledge.yaml').write_text(yaml.safe_dump(dict(
            schemaVersion='1.0.0', id=IDENTITY, name='指南', layer='system')))
        (docs / 'README.md').write_text('remote one\n')
        (docs / 'guide.md').write_text('guide one\n')
        self.git(source, 'add', '.')
        self.git(source, 'commit', '-q', '-m', 'first')
        first = self.git(source, 'rev-parse', 'HEAD')
        self.git(source, 'checkout', '-q', '-b', 'feature')
        (docs / 'README.md').write_text('remote feature\n')
        (docs / 'guide.md').write_text('guide feature\n')
        self.git(source, 'commit', '-qam', 'feature')
        feature = self.git(source, 'rev-parse', 'HEAD')
        self.git(source, 'checkout', '-q', 'trunk')
        bare = self.home / 'remote.git'
        subprocess.run(['git', 'clone', '--quiet', '--bare', '--', str(source), str(bare)],
                       check=True)
        return bare, first, feature

    def map_remote(self, bare, url):
        config = self.home / 'gitconfig-map'
        config.write_text(f'[url "{bare.as_uri()}"]\n\tinsteadOf = {url}\n')
        return patch.dict(os.environ, {'GIT_CONFIG_GLOBAL': str(config)})

    def test_missing_library_requires_confirmed_clone_without_auto_link(self):
        bare, _, _ = self.make_remote()
        url = 'https://example.invalid/team/clone.git'
        ref = dict(id=IDENTITY, repository=url, directory='docs')
        with self.map_remote(bare, url):
            with self.assertRaisesRegex(ValueError, '确认'):
                resolution.resolve_library(ref, self.workspace)
            with self.assertRaisesRegex(ValueError, 'WORK_SPACE'):
                resolution.resolve_library(ref, self.workspace, confirm_clone=True,
                                           clone_to=self.home / 'outside')
            wrong = dict(ref, id=OTHER)
            with self.assertRaisesRegex(ValueError, 'ID'):
                resolution.resolve_library(wrong, self.workspace, confirm_clone=True,
                                           clone_to=self.workspace / 'wrong')
            self.assertFalse((self.workspace / 'wrong').exists())
            destination = self.workspace / 'cloned'
            root = resolution.resolve_library(ref, self.workspace, confirm_clone=True,
                                              clone_to=destination)
            self.assertEqual(root, destination / 'docs')
            self.assertTrue((root / 'knowledge.yaml').is_file())
            metadata = yaml.safe_load((root / 'knowledge.yaml').read_bytes())
            self.assertEqual(metadata['id'], IDENTITY)
            self.assertFalse({'parent', 'children', 'references'} & set(metadata))
            self.assertEqual(resolution.resolve_library(ref, self.workspace), root)

    def test_formal_snapshot_reads_remote_default_branch_and_records_commit(self):
        bare, first, feature = self.make_remote()
        url = 'https://example.invalid/team/guide-read.git'
        local = self.workspace / 'local'
        subprocess.run(['git', 'clone', '--quiet', '--', str(bare), str(local)], check=True)
        self.git(local, 'remote', 'set-url', 'origin', url)
        docs = local / 'docs'
        (docs / 'README.md').write_text('local divergent\n')
        (docs / 'guide.md').write_text('local divergent guide\n')
        self.git(local, 'add', '.')
        self.git(local, 'commit', '-qam', 'local divergent')
        (docs / 'guide.md').write_text('local dirty\n')
        with self.map_remote(bare, url):
            local_snapshot = resolution.read_snapshot(docs, expected_id=IDENTITY)
            self.assertFalse(local_snapshot.formal)
            self.assertIsNone(local_snapshot.commit)
            self.assertEqual((local_snapshot.root / 'guide.md').read_text(), 'local dirty\n')
            with resolution.read_snapshot(docs, formal=True,
                                          expected_id=IDENTITY) as snapshot:
                temp_root = snapshot.root
                self.assertTrue(snapshot.formal)
                self.assertEqual(snapshot.commit, first)
                self.assertEqual(snapshot.branch, 'trunk')
                self.assertEqual(snapshot.metadata['id'], IDENTITY)
                self.assertEqual(snapshot.source, url)
                self.assertEqual((snapshot.root / 'README.md').read_text(), 'remote one\n')
                self.assertEqual((snapshot.root / 'guide.md').read_text(), 'guide one\n')
                self.assertNotEqual(snapshot.root, docs)
            self.assertFalse(temp_root.exists())
            with resolution.read_snapshot(docs, formal=True, source='feature') as snapshot:
                self.assertEqual(snapshot.commit, feature)
                self.assertEqual((snapshot.root / 'guide.md').read_text(), 'guide feature\n')
            with resolution.read_snapshot(docs, formal=True, repository=str(bare),
                                          source=first) as snapshot:
                self.assertEqual(snapshot.commit, first)
                self.assertEqual(snapshot.metadata['id'], IDENTITY)
            with self.assertRaisesRegex(ValueError, 'ID'):
                resolution.read_snapshot(docs, formal=True, expected_id=OTHER)
        self.assertEqual((docs / 'guide.md').read_text(), 'local dirty\n')

    def test_formal_snapshot_failure_never_falls_back_and_hides_credentials(self):
        bare, first, _ = self.make_remote()
        url = 'https://example.invalid/team/secret.git'
        local = self.workspace / 'local'
        subprocess.run(['git', 'clone', '--quiet', '--', str(bare), str(local)], check=True)
        self.git(local, 'remote', 'set-url', 'origin', url)
        docs = local / 'docs'
        with patch.dict(os.environ, {'GIT_CONFIG_GLOBAL': os.devnull}):
            with self.assertRaises(ValueError):
                resolution.read_snapshot(docs, formal=True)
        credential_url = 'https://name:private-token@example.invalid/team/secret.git'
        self.git(local, 'remote', 'set-url', 'origin', credential_url)
        with self.map_remote(bare, credential_url):
            with resolution.read_snapshot(docs, formal=True) as snapshot:
                self.assertEqual(snapshot.commit, first)
                self.assertNotIn('private-token', snapshot.source)
                self.assertEqual(snapshot.source,
                                 'https://example.invalid/team/secret.git')
