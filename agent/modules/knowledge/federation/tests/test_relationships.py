"""Relationship orchestration tests over isolated repositories."""
from __future__ import annotations

import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[5]))
from modules.core.foundation.common.filesystem import transaction as tx
from modules.knowledge.federation import relationships

E = 'KB-11111111-1111-4111-8111-111111111111'
B = 'KB-22222222-2222-4222-8222-222222222222'
S = 'KB-33333333-3333-4333-8333-333333333333'
S2 = 'KB-55555555-5555-4555-8555-555555555555'
A = 'KB-44444444-4444-4444-8444-444444444444'
A2 = 'KB-66666666-6666-4666-8666-666666666666'
OTHER = 'KB-77777777-7777-4777-8777-777777777777'


class RelationshipCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='kbl-rel-')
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

    def git(self, repo, *args):
        subprocess.run(
            ['git', '-C', str(repo), '-c', 'user.name=test',
             '-c', 'user.email=test@example.invalid', *args],
            check=True, capture_output=True, text=True)

    def library(self, name, layer, identity):
        repo = self.workspace / name
        repo.mkdir()
        self.git(repo, 'init', '-q')
        self.git(repo, 'remote', 'add', 'origin',
                 f'https://example.invalid/org/{name}.git')
        root = repo / 'docs'
        root.mkdir()
        self.write_meta(root, layer, identity)
        return root

    def library_in_repo(self, repo, directory, layer, identity):
        root = repo / directory
        root.mkdir(parents=True)
        self.write_meta(root, layer, identity)
        return root

    def write_meta(self, root, layer, identity, **extra):
        data = dict(schemaVersion='1.0.0', id=identity, name=root.name,
                    layer=layer, **extra)
        (root / 'knowledge.yaml').write_text(
            yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
            encoding='utf-8')

    def meta(self, root):
        return yaml.safe_load((root / 'knowledge.yaml').read_bytes())

    def tree(self, path):
        return {p.relative_to(path).as_posix():
                (p.read_bytes(), p.stat().st_mtime_ns)
                for p in path.rglob('*')
                if p.is_file() and '.git' not in p.parts}

    def apply(self, plan, child, parent, **kwargs):
        return relationships.apply(child, parent, plan['approval'], **kwargs)


class RelationshipTests(RelationshipCase):
    def test_view_is_read_only_and_bilateral_match_is_required(self):
        app = self.library('app', 'application', A)
        system = self.library('sys', 'system', S)
        before = self.tree(self.workspace)
        report = relationships.view(app)
        self.assertFalse(report['writes'])
        self.assertFalse(report['parent_status']['effective'])
        self.assertEqual(report['parent_status']['reason'], '未声明父库')
        self.assertEqual(self.tree(self.workspace), before)

        plan = relationships.preview(app, system)
        self.assertEqual(plan['writes'], ['child', 'parent'])
        self.apply(plan, app, system)
        app_data = self.meta(app)
        system_data = self.meta(system)
        self.assertEqual(set(app_data), {'schemaVersion', 'id', 'name', 'layer', 'parent'})
        self.assertEqual(app_data['parent'], dict(
            id=S, repository='https://example.invalid/org/sys.git',
            directory='docs'))
        self.assertEqual(set(app_data['parent']), {'id', 'repository', 'directory'})
        self.assertEqual(system_data['children'], [dict(
            id=A, repository='https://example.invalid/org/app.git',
            directory='docs')])
        self.assertFalse((app / 'parent').exists())
        self.assertFalse(any(p.is_symlink() for p in self.workspace.rglob('*')))

        report = relationships.view(app)
        self.assertTrue(report['parent_status']['effective'])
        self.assertEqual(report['parent_status']['root'], str(system))
        statuses = relationships.view(system)['children_status']
        self.assertTrue(statuses[0]['effective'])
        self.assertEqual(statuses[0]['root'], str(app))

        system_data.pop('children')
        (system / 'knowledge.yaml').write_text(
            yaml.safe_dump(system_data, allow_unicode=True, sort_keys=False),
            encoding='utf-8')
        report = relationships.view(app)
        self.assertFalse(report['parent_status']['effective'])
        self.assertEqual(report['parent_status']['reason'], '对方未声明子库')

    def test_apply_preserves_metadata_file_mode(self):
        app = self.library('app', 'application', A)
        system = self.library('sys', 'system', S)
        os.chmod(app / 'knowledge.yaml', 0o600)
        os.chmod(system / 'knowledge.yaml', 0o640)
        plan = relationships.preview(app, system)
        self.apply(plan, app, system)
        self.assertEqual(
            stat.S_IMODE((app / 'knowledge.yaml').stat().st_mode), 0o600)
        self.assertEqual(
            stat.S_IMODE((system / 'knowledge.yaml').stat().st_mode), 0o640)

    def test_link_requires_approval_and_single_side_is_explicit(self):
        app = self.library('app', 'application', A)
        system = self.library('sys', 'system', S)
        before = self.tree(self.workspace)
        plan = relationships.preview(app, system)
        with self.assertRaisesRegex(ValueError, '授权'):
            relationships.apply(app, system, None)
        with self.assertRaisesRegex(ValueError, '授权'):
            relationships.apply(app, system, 'bad')
        self.assertEqual(self.tree(self.workspace), before)

        result = self.apply(plan, app, system)
        self.assertTrue(result['changed'])
        self.assertEqual([item['labels'] for item in result['written']],
                         [['child'], ['parent']])
        stamps = self.tree(self.workspace)
        again = relationships.preview(app, system)
        self.assertEqual(again['writes'], [])
        result = self.apply(again, app, system)
        self.assertFalse(result['changed'])
        self.assertEqual(self.tree(self.workspace), stamps)

        app2 = self.library('app2', 'application', A2)
        system2 = self.library('sys2', 'system', S2)
        both = relationships.preview(app2, system2)
        single = relationships.preview(app2, system2, side='child')
        self.assertEqual(single['writes'], ['child'])
        self.assertNotEqual(both['approval'], single['approval'])
        with self.assertRaisesRegex(ValueError, '授权'):
            relationships.apply(app2, system2, both['approval'], side='child')
        self.assertNotIn('parent', self.meta(system2))
        relationships.apply(app2, system2, single['approval'], side='child')
        self.assertIn('parent', self.meta(app2))
        self.assertFalse(relationships.view(app2)['parent_status']['effective'])

        app3 = self.library('app3', 'application', OTHER)
        system3 = self.library('sys3', 'system', S)
        plan3 = relationships.preview(app3, system3, side='parent')
        self.assertEqual(plan3['writes'], ['parent'])
        self.apply(plan3, app3, system3, side='parent')
        self.assertNotIn('parent', self.meta(app3))
        self.assertFalse(relationships.view(system3)['children_status'][0]['effective'])
        fill = relationships.preview(app3, system3)
        self.assertEqual(fill['writes'], ['child'])
        self.apply(fill, app3, system3)
        self.assertTrue(relationships.view(app3)['parent_status']['effective'])

    def test_rejects_self_layer_cycle_wrong_identity_and_conflicts(self):
        enterprise = self.library('ent', 'enterprise', E)
        business = self.library('biz', 'business', B)
        system = self.library('sys', 'system', S)
        system2 = self.library('sys2', 'system', S2)
        app = self.library('app', 'application', A)

        with self.assertRaisesRegex(ValueError, '自关联'):
            relationships.preview(app, app)
        with self.assertRaisesRegex(ValueError, '相邻'):
            relationships.preview(app, business)
        with self.assertRaisesRegex(ValueError, '没有上层'):
            relationships.preview(enterprise, system)

        data = self.meta(app)
        data['parent'] = dict(id=OTHER, repository='https://example.invalid/org/sys.git',
                              directory='docs')
        (app / 'knowledge.yaml').write_text(yaml.safe_dump(data), encoding='utf-8')
        report = relationships.view(app)
        self.assertFalse(report['parent_status']['effective'])
        self.assertIn('ID', report['parent_status']['reason'])

        data = self.meta(app)
        data.pop('parent')
        (app / 'knowledge.yaml').write_text(yaml.safe_dump(data), encoding='utf-8')
        system_data = self.meta(system)
        system_data['parent'] = dict(
            id=A, repository='https://example.invalid/org/app.git', directory='docs')
        (system / 'knowledge.yaml').write_text(
            yaml.safe_dump(system_data), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, '环'):
            relationships.preview(app, system)
        system_data.pop('parent')
        (system / 'knowledge.yaml').write_text(
            yaml.safe_dump(system_data), encoding='utf-8')

        plan = relationships.preview(app, system)
        self.apply(plan, app, system)
        with self.assertRaisesRegex(ValueError, '已有父库'):
            relationships.preview(app, system2)
        system_data = self.meta(system)
        system_data['children'][0]['directory'] = 'other'
        (system / 'knowledge.yaml').write_text(
            yaml.safe_dump(system_data), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, '冲突'):
            relationships.preview(app, system)
        system_data = self.meta(system)
        system_data['children'].append(dict(system_data['children'][0]))
        (system / 'knowledge.yaml').write_text(
            yaml.safe_dump(system_data), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, '重复'):
            relationships.preview(app, system)

    def test_partial_failure_keeps_written_side_and_retry_fills_missing(self):
        app = self.library('app', 'application', A)
        system = self.library('sys', 'system', S)
        plan = relationships.preview(app, system)
        real_commit = tx.commit
        failed = []

        def flaky(repo, changes, baseline, **kwargs):
            if Path(repo) == system.parent and not failed:
                failed.append(True)
                raise tx.Conflict('模拟父库写入冲突')
            return real_commit(repo, changes, baseline, **kwargs)

        with patch.object(relationships.tx, 'commit', side_effect=flaky):
            with self.assertRaises(relationships.PartialWriteError) as caught:
                relationships.apply(app, system, plan['approval'])
        self.assertIn('部分失败', str(caught.exception))
        self.assertIn('child', str(caught.exception))
        self.assertIn('parent', str(caught.exception))
        self.assertEqual(caught.exception.result['failed'], ['parent'])
        app_data = self.meta(app)
        self.assertEqual(app_data['parent']['id'], S)
        self.assertNotIn('children', self.meta(system))
        self.assertFalse(relationships.view(app)['parent_status']['effective'])

        child_bytes = (app / 'knowledge.yaml').read_bytes()
        retry = relationships.preview(app, system)
        self.assertEqual(retry['writes'], ['parent'])
        self.assertNotEqual(retry['approval'], plan['approval'])
        self.apply(retry, app, system)
        self.assertEqual((app / 'knowledge.yaml').read_bytes(), child_bytes)
        self.assertTrue(relationships.view(app)['parent_status']['effective'])

        app2 = self.library('app2', 'application', A2)
        system2 = self.library('sys2', 'system', S2)
        stale = relationships.preview(app2, system2)
        data = self.meta(system2)
        data['name'] = 'external edit'
        (system2 / 'knowledge.yaml').write_text(
            yaml.safe_dump(data), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, '授权'):
            relationships.apply(app2, system2, stale['approval'])
        self.assertNotIn('parent', self.meta(app2))

    def test_unlink_and_reparent_preserve_unrelated_children(self):
        system = self.library('sys', 'system', S)
        system2 = self.library('sys2', 'system', S2)
        first = self.library('first', 'application', A)
        second = self.library('second', 'application', A2)
        for child in (first, second):
            self.apply(relationships.preview(child, system), child, system)

        plan = relationships.preview(first, system, action='unlink')
        self.assertEqual(plan['writes'], ['child', 'parent'])
        self.apply(plan, first, system, action='unlink')
        self.assertNotIn('parent', self.meta(first))
        self.assertEqual([ref['id'] for ref in self.meta(system)['children']], [A2])
        self.assertEqual(self.meta(second)['parent']['id'], S)

        reparent = relationships.preview(second, system2, action='reparent')
        self.assertEqual(reparent['writes'], ['parent', 'old_parent', 'child'])
        self.apply(reparent, second, system2, action='reparent')
        self.assertEqual(self.meta(second)['parent']['id'], S2)
        self.assertEqual([ref['id'] for ref in self.meta(system2)['children']], [A2])
        self.assertNotIn('children', self.meta(system))
        self.assertTrue(relationships.view(second)['parent_status']['effective'])
        with self.assertRaisesRegex(ValueError, '父库未变更'):
            relationships.preview(second, system2, action='reparent')
        with self.assertRaisesRegex(ValueError, '无现有父库'):
            relationships.preview(first, system2, action='reparent')

    def test_references_only_write_consumer_without_backlink_or_symlinks(self):
        app = self.library('app', 'application', A)
        business = self.library('biz', 'business', B)
        target_before = self.tree(business)
        plan = relationships.preview_reference(app, business)
        self.assertEqual(plan['writes'], ['consumer'])
        self.assertNotIn('references', self.meta(app))
        result = relationships.apply_reference(app, business, plan['approval'])
        self.assertTrue(result['changed'])
        self.assertEqual(self.tree(business), target_before)
        refs = self.meta(app)['references']
        self.assertEqual(refs, [dict(
            id=B, repository='https://example.invalid/org/biz.git',
            directory='docs')])
        self.assertFalse(any(p.is_symlink() for p in self.workspace.rglob('*')))
        self.assertNotIn('children', self.meta(business))
        self.assertNotIn('parent', self.meta(business))
        status = relationships.view(app)['references_status']
        self.assertTrue(status[0]['resolved'])
        self.assertEqual(status[0]['root'], str(business))

        remove = relationships.preview_reference(app, business, action='remove')
        self.apply_reference_plan(app, business, remove, action='remove')
        self.assertNotIn('references', self.meta(app))
        self.assertEqual(self.tree(business), target_before)

    def apply_reference_plan(self, consumer, target, plan, *, action='add'):
        return relationships.apply_reference(
            consumer, target, plan['approval'], action=action)

    def test_same_repo_relationships_store_local_relative_directories(self):
        repo = self.workspace / 'multi'
        repo.mkdir()
        self.git(repo, 'init', '-q')
        self.git(repo, 'remote', 'add', 'origin',
                 'https://example.invalid/org/multi.git')
        system = self.library_in_repo(repo, 'system/docs', 'system', S)
        app = self.library_in_repo(repo, 'application/docs', 'application', A)
        plan = relationships.preview(app, system)
        self.apply(plan, app, system)
        self.assertEqual(self.meta(app)['parent'], dict(
            id=S, repository='local', directory='system/docs'))
        self.assertEqual(self.meta(system)['children'], [dict(
            id=A, repository='local', directory='application/docs')])
        self.assertTrue(relationships.view(app)['parent_status']['effective'])

    def test_view_reports_unavailable_reference_without_writing(self):
        app = self.library('app', 'application', A)
        data = self.meta(app)
        data['references'] = [dict(
            id=OTHER, repository='https://example.invalid/org/missing.git',
            directory='docs')]
        (app / 'knowledge.yaml').write_text(
            yaml.safe_dump(data), encoding='utf-8')
        before = self.tree(self.workspace)
        report = relationships.view(app)
        self.assertFalse(report['references_status'][0]['resolved'])
        self.assertIn('未找到', report['references_status'][0]['reason'])
        self.assertEqual(self.tree(self.workspace), before)

    def test_legacy_markers_and_interrupted_transaction_stop_writes(self):
        app = self.library('app', 'application', A)
        system = self.library('sys', 'system', S)
        marker = app / '.docsconfig'
        marker.write_text('legacy\n', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, '迁移'):
            relationships.preview(app, system)
        marker.unlink()
        (system.parent / '.filesystem-transaction').mkdir()
        with self.assertRaisesRegex(ValueError, '恢复'):
            relationships.preview(app, system)
        self.assertNotIn('parent', self.meta(app))


if __name__ == '__main__':
    unittest.main()
