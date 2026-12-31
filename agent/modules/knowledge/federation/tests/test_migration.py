"""Migration tests: four layers, identity rules, refusal and rollback safety."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from modules.knowledge.federation import migration, relationships  # noqa: E402
from modules.knowledge.distribution import lifecycle  # noqa: E402

ENTERPRISE = 'KB-11111111-1111-4111-8111-111111111111'
BUSINESS = 'KB-22222222-2222-4222-8222-222222222222'
SYSTEM = 'KB-33333333-3333-4333-8333-333333333333'
REFERENCE = 'KB-44444444-4444-4444-8444-444444444444'


class MigrationTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        env = patch.dict(os.environ, dict(
            HOME=str(self.home), GIT_CONFIG_NOSYSTEM='1',
            GIT_ALLOW_PROTOCOL='file', GIT_CONFIG_GLOBAL=os.devnull))
        env.start()
        self.addCleanup(env.stop)
        self.workspace = self.home / 'workspace'
        (self.home / '.agents').mkdir(parents=True)
        (self.home / '.agents/configs').write_text(
            f'WORK_SPACE={self.workspace}\n', encoding='utf-8')
        self.workspace.mkdir(parents=True)

    def git(self, repo, *args):
        return subprocess.check_output(
            ['git', '-c', 'user.name=test', '-c', 'user.email=test@example.invalid',
             *args], cwd=repo, stderr=subprocess.PIPE, text=True).strip()

    def repo_url(self, name):
        return f'https://example.invalid/org/{name}.git'

    def legacy_library(self, name, layer, *, library_id=None, self_data=None,
                       links=(), extra_config='FEATURE_FLAG=keep\n',
                       doc_dir='docs', manifest=True, body_extra=''):
        repo = self.workspace / name
        repo.mkdir(parents=True)
        self.git(repo, 'init', '-q', '-b', 'trunk')
        self.git(repo, 'remote', 'add', 'origin', self.repo_url(name))
        root = repo / doc_dir
        knowledge = root / 'knowledge'
        knowledge.mkdir(parents=True)
        (knowledge / 'example.md').write_text(
            f'# 示例\n\n正文 {name}。\n{body_extra}', encoding='utf-8')
        config = [
            f'REPO_DIR={repo.name}',
            f'DOC_DIR={doc_dir}',
            'AGENT_ROOT=/legacy/agent',
            'AGENT_DIR=agent',
            'SOURCE=file',
            'BASELINE_VERSION=2026.1',
        ]
        if layer is not None:
            config.append(f'KNOWLEDGE_TYPE={layer}')
        if library_id is not None:
            config.append(f'LIBRARY_ID={library_id}')
        if extra_config:
            config.append(extra_config.rstrip('\n'))
        (repo / '.docsconfig').write_text(
            '\n'.join(config) + '\n', encoding='utf-8')
        if manifest:
            data = {}
            if self_data is not None:
                data['self'] = self_data
            data['links'] = list(links)
            (root / 'knowledge-links.yaml').write_text(
                yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
                encoding='utf-8')
        return repo, root

    def link(self, name, kind, *, dir_name='docs', target_layer=None,
             entity_ids=None):
        entry = {
            'type': kind,
            'repository': self.repo_url(name),
            'path': '${WORK_SPACE}/' + name,
            'dir': dir_name,
        }
        if kind == 'dependency':
            entry['name'] = name
            entry['target_layer'] = target_layer
            entry['entity_ids'] = entity_ids or ['ENT-EXAMPLE']
        return entry

    def four_layers(self):
        enterprise, ent_root = self.legacy_library(
            'enterprise', 'meta', library_id='enterprise-legacy',
            links=[self.link('business', 'child')])
        business, biz_root = self.legacy_library(
            'business', 'business', library_id='legacy-business-name',
            self_data={'id': BUSINESS, 'name': '业务库', 'layer': 'business'},
            links=[self.link('enterprise', 'parent'),
                   self.link('system', 'child')])
        system, sys_root = self.legacy_library(
            'system', 'system', library_id=SYSTEM,
            links=[self.link('business', 'parent'),
                   self.link('application', 'child')])
        application, app_root = self.legacy_library(
            'application', 'application', library_id=None,
            extra_config='FEATURE_FLAG=keep\n',
            links=[self.link('system', 'parent'),
                   self.link('enterprise', 'dependency',
                             target_layer='enterprise')],
            body_extra=f'引用 {SYSTEM} 和 {ENTERPRISE}。\n')
        return {
            'enterprise': (enterprise, ent_root),
            'business': (business, biz_root),
            'system': (system, sys_root),
            'application': (application, app_root),
        }

    def test_four_layer_migration_preserves_body_config_refs_and_ownership(self):
        layers = self.four_layers()
        plans = {}
        for layer, (_, root) in layers.items():
            plan = migration.preview(root)
            self.assertEqual(plan['operation'], 'kb-migrate')
            self.assertEqual(plan['status'], 'ready')
            self.assertTrue(plan['writes'])
            plans[layer] = plan
        (app_repo, app_root) = layers['application']
        preview = plans['application']
        preview_again = migration.preview(app_root)
        self.assertEqual(preview, preview_again)

        results = {}
        for layer, (_, root) in layers.items():
            results[layer] = migration.apply(root, plans[layer]['approval'])
            self.assertTrue(results[layer]['changed'])
        # Every body file stays byte-identical and references stay unchanged.
        for layer, (_, root) in layers.items():
            body_before = plans[layer]['body_digest']
            body_after = migration._document_digest(root)
            self.assertEqual(body_before, body_after)
            self.assertEqual(plans[layer]['references'],
                             migration._reference_digest(root))
            self.assertTrue((root / 'knowledge.yaml').is_file())
            self.assertFalse((root / 'knowledge-links.yaml').exists())
            config = (root.parent / '.docsconfig').read_text(encoding='utf-8')
            self.assertIn('DOC_DIR=docs', config)
            self.assertIn('FEATURE_FLAG=keep', config)
            self.assertNotIn('LIBRARY_ID=', config)
            self.assertNotIn('KNOWLEDGE_TYPE=', config)
            self.assertNotIn('BASELINE_VERSION=', config)
            # Repeat preview/apply is idempotent under the same approval.
            repeat = migration.preview(root)
            self.assertEqual(repeat['status'], 'compatible')
            self.assertFalse(repeat['writes'])
            self.assertEqual(repeat['changes'], [])
            noop = migration.apply(root, plans[layer]['approval'])
            self.assertFalse(noop['changed'])
            backed = Path(results[layer]['backup'])
            self.assertTrue((backed / 'files').is_dir())
        # Identity priorities: valid self.id, valid LIBRARY_ID, deterministic name.
        business_meta = lifecycle.read_metadata(layers['business'][1])
        system_meta = lifecycle.read_metadata(layers['system'][1])
        enterprise_meta = lifecycle.read_metadata(layers['enterprise'][1])
        self.assertEqual(business_meta['id'], BUSINESS)
        self.assertEqual(system_meta['id'], SYSTEM)
        self.assertEqual(enterprise_meta['name'], 'enterprise-legacy')
        self.assertTrue(migration._valid_id(enterprise_meta['id']))
        self.assertEqual(enterprise_meta['layer'], 'enterprise')
        # Relationship locators resolve and are effective both ways.
        app_view = relationships.view(app_root)
        self.assertTrue(app_view['parent_status']['effective'], app_view)
        self.assertEqual(len(app_view['references_status']), 1)
        self.assertTrue(app_view['references_status'][0]['resolved'])
        ent_view = relationships.view(layers['enterprise'][1])
        self.assertTrue(ent_view['children_status'][0]['effective'], ent_view)
        sys_view = relationships.view(layers['system'][1])
        self.assertTrue(sys_view['parent_status']['effective'], sys_view)
        self.assertTrue(sys_view['children_status'][0]['effective'], sys_view)

    def test_identity_conflicts_and_duplicate_ids_stop(self):
        repo, root = self.legacy_library(
            'subject', 'system', library_id=REFERENCE,
            self_data={'id': SYSTEM, 'layer': 'system'},
            links=[self.link('peer', 'dependency', target_layer='system')])
        peer_repo, peer_root = self.legacy_library(
            'peer', 'system', library_id=SYSTEM,
            body_extra=f'{SYSTEM}\n{REFERENCE}\n')
        with self.assertRaisesRegex(migration.MigrationError, '双身份均被引用'):
            migration.preview(root)

        # Only one id is referenced: referenced one wins while self.id priority
        # holds when neither is referenced.
        (peer_root / 'knowledge/example.md').write_text(
            f'引用 {REFERENCE}\n', encoding='utf-8')
        plan = migration.preview(root)
        self.assertEqual(plan['identity']['id'], REFERENCE)
        self.assertEqual(plan['identity']['source'], 'LIBRARY_ID')

        # Duplicate explicit identity in another library stops migration.
        other_repo, other_root = self.legacy_library(
            'other', 'system', library_id=SYSTEM, manifest=False)
        (other_root / 'knowledge.yaml').write_text(
            yaml.safe_dump({'schemaVersion': '1.0.0', 'id': REFERENCE,
                            'name': 'other', 'layer': 'system'}),
            encoding='utf-8')
        with self.assertRaisesRegex(migration.MigrationError, '重号'):
            migration.preview(root)

    def test_name_only_generates_stable_id_and_preserves_name(self):
        repo, root = self.legacy_library(
            'named', 'business', library_id='legacy-name',
            self_data={'name': '业务名称', 'layer': 'business'},
            extra_config='FEATURE_FLAG=keep\nLIBRARY_NAME=旧名\n')
        first = migration.preview(root)
        second = migration.preview(root)
        self.assertEqual(first['identity']['id'], second['identity']['id'])
        self.assertTrue(migration._valid_id(first['identity']['id']))
        self.assertEqual(first['identity']['name'], '业务名称')
        self.assertEqual(first['identity']['source'], 'name-generated')

    def test_both_unreferenced_uses_self_id_and_missing_workspace_stops(self):
        _, root = self.legacy_library(
            'choose', 'system', library_id=REFERENCE,
            self_data={'id': SYSTEM, 'layer': 'system'})
        plan = migration.preview(root)
        self.assertEqual(plan['identity']['id'], SYSTEM)
        self.assertEqual(plan['identity']['source'], 'self.id')
        (self.home / '.agents/configs').unlink()
        with self.assertRaisesRegex(migration.MigrationError, 'WORK_SPACE'):
            migration.preview(root)

    def test_name_only_old_identity_referenced_stops(self):
        _, root = self.legacy_library(
            'named', 'business', library_id='legacy-name',
            self_data={'name': '业务名称', 'layer': 'business'})
        self.legacy_library(
            'peer', 'business', library_id='peer-name',
            body_extra='引用 legacy-name\n')
        with self.assertRaisesRegex(migration.MigrationError, '旧身份仍被引用'):
            migration.preview(root)

    def test_lock_covers_apply_plan_and_rollback(self):
        from contextlib import contextmanager

        repo, root = self.legacy_library('locked', 'system', manifest=True)
        plan = migration.preview(root)
        events = []

        @contextmanager
        def tracked_exclusive(path):
            events.append(('lock', Path(path)))
            try:
                yield
            finally:
                events.append(('unlock', Path(path)))

        real_build = migration._build_plan

        def tracked_build(target):
            events.append(('plan', Path(target)))
            return real_build(target)

        with patch.object(migration.tx, 'exclusive', tracked_exclusive), \
                patch.object(migration, '_build_plan', tracked_build):
            migration.apply(root, plan['approval'])
        self.assertEqual(events, [
            ('lock', repo), ('plan', root), ('unlock', repo)])

        events.clear()
        real_rollback = migration._rollback_record

        def tracked_rollback(repo_arg, root_arg, record, record_path, auto=False):
            events.append(('rollback', Path(repo_arg)))
            return real_rollback(repo_arg, root_arg, record, record_path, auto=auto)

        with patch.object(migration.tx, 'exclusive', tracked_exclusive), \
                patch.object(migration, '_rollback_record', tracked_rollback):
            migration.rollback(root, plan['approval'])
        self.assertEqual(events, [
            ('lock', repo), ('rollback', repo), ('unlock', repo)])

    def test_unknown_formats_and_versions_refuse(self):
        missing = self.workspace / 'missing' / 'docs'
        missing.mkdir(parents=True)
        self.git(missing.parent, 'init', '-q')
        self.git(missing.parent, 'remote', 'add', 'origin',
                 self.repo_url('missing'))
        with self.assertRaisesRegex(migration.MigrationError, '无法识别旧结构'):
            migration.preview(missing)

        bad_layer, bad_layer_root = self.legacy_library(
            'bad-layer', 'unknown', manifest=False)
        with self.assertRaisesRegex(migration.MigrationError, '未知知识库层级'):
            migration.preview(bad_layer_root)

        bad_model, bad_model_root = self.legacy_library(
            'bad-model', 'system', manifest=False)
        config = (bad_model / '.docsconfig').read_text(encoding='utf-8')
        (bad_model / '.docsconfig').write_text(
            config + 'MODEL_VERSION=definitions-99\n', encoding='utf-8')
        with self.assertRaisesRegex(migration.MigrationError, '未知模型版本'):
            migration.preview(bad_model_root)

        bad_manifest, bad_manifest_root = self.legacy_library(
            'bad-manifest', 'system')
        (bad_manifest_root / 'knowledge-links.yaml').write_text(
            'links:\n  - type: weird\n', encoding='utf-8')
        with self.assertRaisesRegex(migration.MigrationError, '类型未知'):
            migration.preview(bad_manifest_root)

        bad_meta, bad_meta_root = self.legacy_library(
            'bad-meta', 'system', manifest=False)
        (bad_meta_root / 'knowledge.yaml').write_text(
            'schemaVersion: "2.0.0"\nid: ' + SYSTEM + '\nname: x\nlayer: system\n',
            encoding='utf-8')
        with self.assertRaisesRegex(migration.MigrationError, '未知现有元数据'):
            migration.preview(bad_meta_root)

        compatible, compatible_root = self.legacy_library(
            'compatible', 'system', manifest=False)
        (compatible / '.docsconfig').write_text(
            'DOC_DIR=docs\nFEATURE_FLAG=keep\n', encoding='utf-8')
        (compatible_root / 'knowledge.yaml').write_text(
            yaml.safe_dump({'schemaVersion': '1.0.0', 'id': SYSTEM,
                            'name': 'x', 'layer': 'system'}),
            encoding='utf-8')
        plan = migration.preview(compatible_root)
        self.assertEqual(plan['status'], 'compatible')
        self.assertFalse(plan['writes'])

    def test_stale_approval_stops_without_writes(self):
        repo, root = self.legacy_library('stale', 'system', manifest=False)
        plan = migration.preview(root)
        (root / 'knowledge/example.md').write_text('changed externally\n',
                                                   encoding='utf-8')
        before = (repo / '.docsconfig').read_bytes()
        with self.assertRaisesRegex(migration.MigrationError, '快照变化'):
            migration.apply(root, plan['approval'])
        self.assertEqual((repo / '.docsconfig').read_bytes(), before)
        self.assertFalse((root / 'knowledge.yaml').exists())

    def test_failure_rollback_restores_batch_files_and_preserves_external(self):
        repo, root = self.legacy_library('rollback', 'system', manifest=True)
        plan = migration.preview(root)
        calls = []

        def checkpoint(relative, stage):
            calls.append((relative, stage))
            if len(calls) == 1:
                # External edit after the first batch write.
                (root / 'knowledge.yaml').write_text(
                    'external: preserve-me\n', encoding='utf-8')
            elif len(calls) == 2:
                raise RuntimeError('injected failure')

        with self.assertRaises(migration.MigrationError) as caught:
            migration.apply(root, plan['approval'], checkpoint=checkpoint)
        result = caught.exception.result
        self.assertEqual(result['status'], 'failed')
        self.assertIn('injected failure', result['error'])
        report = result['rollback']
        self.assertTrue(report['changed'])
        preserved = [item['path'] for item in report['preserved_external']]
        self.assertIn('docs/knowledge.yaml', preserved)
        self.assertIn('.docsconfig', report['restored'])
        self.assertIn('KNOWLEDGE_TYPE=system',
                      (repo / '.docsconfig').read_text(encoding='utf-8'))
        self.assertEqual((root / 'knowledge.yaml').read_text(encoding='utf-8'),
                         'external: preserve-me\n')
        self.assertTrue((root / 'knowledge-links.yaml').is_file())
        self.assertTrue(Path(result['evidence']).is_file())
        evidence = json.loads(Path(result['evidence']).read_text())
        self.assertEqual(evidence['status'], 'rolled_back')
        self.assertEqual(evidence['rollback']['preserved_external'][0]['path'],
                         'docs/knowledge.yaml')

    def test_interruption_then_rollback_with_approval(self):
        repo, root = self.legacy_library('interrupt', 'system', manifest=True)
        plan = migration.preview(root)
        before = {
            'config': (repo / '.docsconfig').read_bytes(),
            'links': (root / 'knowledge-links.yaml').read_bytes(),
            'body': (root / 'knowledge/example.md').read_bytes(),
        }

        def interrupt(relative, stage):
            raise KeyboardInterrupt()

        with self.assertRaises(KeyboardInterrupt):
            migration.apply(root, plan['approval'], checkpoint=interrupt)
        self.assertTrue((root / 'knowledge.yaml').exists())
        with self.assertRaisesRegex(migration.MigrationError, '存在中断迁移'):
            migration.apply(root, plan['approval'])
        with self.assertRaisesRegex(migration.MigrationError, '缺少授权或范围变化'):
            migration.rollback(root, 'bad-approval')
        rolled = migration.rollback(root, plan['approval'])
        self.assertEqual(rolled['status'], 'rolled_back')
        self.assertFalse((root / 'knowledge.yaml').exists())
        self.assertEqual((repo / '.docsconfig').read_bytes(), before['config'])
        self.assertEqual((root / 'knowledge-links.yaml').read_bytes(),
                         before['links'])
        self.assertEqual((root / 'knowledge/example.md').read_bytes(),
                         before['body'])
        with self.assertRaisesRegex(migration.MigrationError, '没有可回退'):
            migration.rollback(root, plan['approval'])

    def test_rollback_after_success_preserves_later_external_edit(self):
        repo, root = self.legacy_library('success', 'system', manifest=True)
        plan = migration.preview(root)
        applied = migration.apply(root, plan['approval'])
        self.assertTrue(applied['changed'])
        (root / 'knowledge.yaml').write_text('external edit\n', encoding='utf-8')
        rolled = migration.rollback(root, plan['approval'])
        self.assertEqual(rolled['status'], 'rolled_back')
        self.assertTrue((repo / '.docsconfig').is_file())
        self.assertIn('KNOWLEDGE_TYPE=system',
                      (repo / '.docsconfig').read_text(encoding='utf-8'))
        self.assertTrue((root / 'knowledge-links.yaml').is_file())
        self.assertEqual((root / 'knowledge.yaml').read_text(encoding='utf-8'),
                         'external edit\n')
        self.assertEqual([item['path'] for item in rolled['preserved_external']],
                         ['docs/knowledge.yaml'])

    def test_config_with_only_kb_keys_is_removed_after_migration(self):
        repo, root = self.legacy_library(
            'no-extra', 'system', manifest=False, extra_config='')
        # Drop non-KB locator fields for this case to exercise deletion.
        (repo / '.docsconfig').write_text(
            'KNOWLEDGE_TYPE=system\nLIBRARY_ID=' + SYSTEM + '\n',
            encoding='utf-8')
        plan = migration.preview(root)
        self.assertIsNone(plan['preserved_config'])
        migration.apply(root, plan['approval'])
        self.assertFalse((repo / '.docsconfig').exists())
        self.assertEqual(lifecycle.read_metadata(root)['id'], SYSTEM)

    def test_same_repo_local_sibling_reference(self):
        repo = self.workspace / 'mono'
        repo.mkdir()
        self.git(repo, 'init', '-q', '-b', 'trunk')
        self.git(repo, 'remote', 'add', 'origin', self.repo_url('mono'))
        ent_root = repo / 'enterprise'
        app_root = repo / 'application'
        for root, layer, lib_id in ((ent_root, 'enterprise', ENTERPRISE),
                                     (app_root, 'business', BUSINESS)):
            (root / 'knowledge').mkdir(parents=True)
            (root / 'knowledge/example.md').write_text('正文\n', encoding='utf-8')
            (root / '.docsconfig').write_text(
                f'DOC_DIR={root.relative_to(repo).as_posix()}\n'
                f'KNOWLEDGE_TYPE={layer}\nLIBRARY_ID={lib_id}\n',
                encoding='utf-8')
        (ent_root / 'knowledge-links.yaml').write_text(
            yaml.safe_dump({'links': [{
                'type': 'child', 'repository': self.repo_url('mono'),
                'path': '${WORK_SPACE}/mono', 'dir': 'application'}]}),
            encoding='utf-8')
        (app_root / 'knowledge-links.yaml').write_text(
            yaml.safe_dump({'links': [{
                'type': 'parent', 'repository': self.repo_url('mono'),
                'path': '${WORK_SPACE}/mono', 'dir': 'enterprise'}]}),
            encoding='utf-8')
        ent_plan = migration.preview(ent_root)
        app_plan = migration.preview(app_root)
        self.assertEqual(ent_plan['metadata']['children'][0]['repository'], 'local')
        self.assertEqual(app_plan['metadata']['parent']['repository'], 'local')
        migration.apply(ent_root, ent_plan['approval'])
        migration.apply(app_root, app_plan['approval'])
        view = relationships.view(app_root)
        self.assertTrue(view['parent_status']['effective'], view)


if __name__ == '__main__':
    unittest.main()
