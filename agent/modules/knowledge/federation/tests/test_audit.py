"""Read-only audit, entity references and repair routing tests."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

AGENT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(AGENT))
from modules.knowledge.federation import audit, entity_refs, relationships  # noqa: E402
from modules.knowledge.instance.cli.scripts.knowledge_validation import links as validation_links  # noqa: E402

E = 'KB-11111111-1111-4111-8111-111111111111'
B = 'KB-22222222-2222-4222-8222-222222222222'
X = 'KB-33333333-3333-4333-8333-333333333333'


class AuditTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='kbl-audit-')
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

    def library(self, name, layer, identity, *, parent=None, children=(),
                references=(), entities=(), body=''):
        repo = self.workspace / name
        repo.mkdir()
        self.git(repo, 'init', '-q', '-b', 'main')
        self.git(repo, 'remote', 'add', 'origin',
                 f'https://github.com/org/{name}.git')
        root = repo / 'docs'
        root.mkdir()
        data = {'schemaVersion': '1.0.0', 'id': identity,
                'name': name, 'layer': layer}
        if parent:
            data['parent'] = parent
        if children:
            data['children'] = list(children)
        if references:
            data['references'] = list(references)
        (root / 'knowledge.yaml').write_text(
            yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
            encoding='utf-8')
        for entity_id, relative, extra in entities:
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                '---\nontology:\n  id: "%s"\n  title: "T"\n---\n# T\n%s\n' % (
                    entity_id, extra),
                encoding='utf-8')
        if body:
            (root / 'knowledge' / 'body.md').write_text(body, encoding='utf-8')
        return repo, root

    def locator(self, name, identity):
        return {'id': identity,
                'repository': f'https://github.com/org/{name}.git',
                'directory': 'docs'}

    def tree(self, root):
        return {p.relative_to(root).as_posix(): p.read_bytes()
                for p in root.rglob('*') if p.is_file() and '.git' not in p.parts}

    def test_effective_relations_resolve_entities_and_unlinked_not_inferred(self):
        ent_repo, ent = self.library(
            'ent', 'enterprise', E,
            children=[self.locator('biz', B)],
            entities=[('EC-X', 'knowledge/business/EC-X.md', '企业实体')])
        biz_repo, biz = self.library(
            'biz', 'business', B,
            parent=self.locator('ent', E),
            entities=[('BS-X', 'knowledge/business/BS-X.md', '业务实体')])
        other_repo, other = self.library(
            'other', 'enterprise', X,
            entities=[('ENT-ONLY', 'knowledge/enterprise/ENT-ONLY.md', '未登记')])
        resolved = entity_refs.resolve(biz, 'EC-X')
        self.assertTrue(resolved['resolved'])
        self.assertEqual(resolved['scope'], 'parent')
        self.assertEqual(Path(resolved['root']), ent.resolve())
        self.assertEqual(resolved['via'], ['parent'])
        self.assertEqual(entity_refs.resolve(ent, 'BS-X')['scope'], 'child')
        missing = entity_refs.resolve(biz, 'ENT-ONLY')
        self.assertFalse(missing['resolved'])
        self.assertIn('未在已生效关系', missing['reason'])
        # Effective relationship also supports the existing validation consumer.
        parent = validation_links.load_parent(biz)
        self.assertIsNotNone(parent)
        self.assertEqual(parent.local_doc_root(), ent)
        self.assertEqual(parent.knowledge_type, 'enterprise')
        self.assertEqual(
            validation_links.parent_web_base(parent),
            'https://github.com/org/ent/blob/main/docs',
        )
        self.assertEqual(validation_links.cross_layer_href(
            biz, 'EC-X', hierarchy='EC'),
            'https://github.com/org/ent/blob/main/docs/knowledge/business/EC/EC-X.md')

    def test_reference_resolution_expands_wide_graph_by_depth(self):
        leaf_id = 'KB-00000000-0000-4000-8000-000000000300'
        _, leaf = self.library(
            'leaf', 'enterprise', leaf_id,
            entities=[('ENT-X', 'knowledge/enterprise/ENT-X.md', '')])
        branches = []
        for index in range(4):
            branch_id = f'KB-00000000-0000-4000-8000-0000000001{index:02d}'
            references = ([self.locator('leaf', leaf_id)] if index == 3 else [])
            self.library(f'branch{index}', 'business', branch_id,
                         references=references)
            branches.append(self.locator(f'branch{index}', branch_id))
        root_id = 'KB-00000000-0000-4000-8000-000000000200'
        _, root = self.library('root', 'system', root_id, references=branches)
        resolved = entity_refs.resolve(root, 'ENT-X')
        self.assertTrue(resolved['resolved'])
        self.assertEqual(resolved['scope'], 'reference')
        self.assertEqual(Path(resolved['root']), leaf.resolve())
        self.assertEqual(resolved['via'], ['reference', 'reference'])

    def test_invalid_relation_does_not_block_unrelated_local_checks(self):
        _, ent = self.library('ent', 'enterprise', E,
                              entities=[('ENT-X', 'knowledge/enterprise/ENT-X.md', '')])
        _, biz = self.library(
            'biz', 'business', B,
            parent=self.locator('ent', E),
            entities=[('BS-X', 'knowledge/business/BS-X.md', '')],
            body='本地正文')
        # Parent lacks reciprocal child declaration, so relation is not effective.
        self.assertFalse(relationships.view(biz)['parent_status']['effective'])
        self.assertIsNone(validation_links.load_parent(biz))
        report = audit.inspect(biz)
        self.assertFalse(report['writes'])
        codes = {item['code'] for item in report['findings']}
        self.assertIn('parent_ineffective', codes)
        routes = {item['category']: item['skill'] for item in report['repairs']}
        # Local entity list remains available; no workspace bijection is inferred.
        self.assertIn('BS-X', entity_refs.entities(biz)[0])
        self.assertFalse(entity_refs.resolve(biz, 'ENT-X')['resolved'])

    def test_entity_missing_http_broken_link_and_readonly_audit(self):
        _, ent = self.library(
            'ent', 'enterprise', E,
            children=[self.locator('biz', B)],
            entities=[('ENT-X', 'knowledge/enterprise/ENT-X.md', '')])
        http = 'https://github.com/org/ent/blob/main/docs/knowledge/enterprise/ENT-MISSING.md'
        _, biz = self.library(
            'biz', 'business', B,
            parent=self.locator('ent', E),
            entities=[('BS-X', 'knowledge/business/BS-X.md',
                       f'[缺失实体]({http}) 与 [本地缺失](nope.md)')],
            body='引用内容')
        before = self.tree(self.workspace)
        report = audit.inspect(biz)
        codes = {item['code'] for item in report['findings']}
        self.assertIn('entity_missing', codes)
        self.assertIn('broken_link', codes)
        self.assertIn('index_missing', codes)
        self.assertTrue(report['index']['required'])
        routes = {item['category']: item['skill'] for item in report['repairs']}
        self.assertEqual(routes.get('content'), 'kn-build')
        self.assertEqual(routes.get('index'), 'kn-index')
        self.assertEqual(self.tree(self.workspace), before)
        self.assertFalse((biz / 'INDEX-GUIDE.md').exists())

    def test_empty_legacy_and_fact_conflict_routes(self):
        empty = self.base / 'empty'
        empty.mkdir()
        before = self.tree(empty)
        report = audit.inspect(empty)
        self.assertEqual([item['category'] for item in report['repairs']], ['init'])
        self.assertEqual(report['findings'][0]['code'], 'missing_structure')
        self.assertEqual(self.tree(empty), before)

        legacy = self.base / 'legacy'
        legacy.mkdir()
        (legacy / '.docsconfig').write_text(
            'KNOWLEDGE_TYPE=system\nLIBRARY_ID=old\n', encoding='utf-8')
        report = audit.inspect(legacy)
        self.assertEqual(report['findings'][0]['code'], 'legacy_structure')
        self.assertEqual(report['repairs'][0]['skill'], 'kb-migrate')

        groups = audit.repairs([
            {'code': 'fact_conflict', 'detail': '冲突', 'category': 'fact_conflict'},
        ])
        self.assertEqual(groups[0]['category'], 'human')
        self.assertIsNone(groups[0]['skill'])



if __name__ == '__main__':
    unittest.main()
