"""Relation, federation and permission regressions for unified knowledge validation."""
import os
import unittest
from pathlib import Path
from validation_fixture import ValidationCase, entity


class ValidationRelationTests(ValidationCase):
    def test_mdg_without_ds_is_valid(self):
        self.config('business')
        self.put('knowledge/data/MDG-VAS.md', """---
type: Master Data Domain
title: VAS
description: Test MDG
tags: [data, MDG]
timestamp: "2026-11-07T00:00:00+08:00"
id: MDG-VAS
perspective: data
hierarchy: MDG
layer_scope: business
---
<!-- markdownlint-disable-next-line MD025 -->
# VAS
## 关系
## 跨视角
## 详细说明
Test.
""")
        data = self.run_cli()
        self.assertFalse(any(x['rule'] == 'relations.required' and x['path'].endswith('MDG-VAS.md') for x in data['checks']))

    def test_ds_implements_mdg_without_mdg_reverse(self):
        # MDG 首次定义在 business；系统库 DS 单侧 implements_to，不要求 MDG 回写。
        self.config('system')
        business = self.base / 'business'
        business.mkdir()
        (business / '.docsconfig').write_text(
            f'AGENT_ROOT={self.base}\nAGENT_DIR=agents\nREPO_DIR=business\nDOC_DIR=docs\nKNOWLEDGE_TYPE=business\n')
        (business / 'docs/knowledge/data').mkdir(parents=True)
        (business / 'docs/knowledge/data/MDG-VAS.md').write_text("""---
type: Master Data Domain
title: VAS
description: Test MDG
tags: [data, MDG]
timestamp: "2026-11-07T00:00:00+08:00"
id: MDG-VAS
perspective: data
hierarchy: MDG
layer_scope: business
---
<!-- markdownlint-disable-next-line MD025 -->
# VAS
## 关系
## 跨视角
## 详细说明
Test.
""")
        self.put('knowledge-links.yaml', 'links:\n'
                 '  - type: parent\n'
                 '    repository: https://github.com/test/business.git\n'
                 '    path: ${WORK_SPACE}/business\n'
                 '    dir: docs\n'
                 '    name: business\n')
        self.put('knowledge/data/MDG-VAS/DS-VAS/DS-VAS.md', """---
type: Data Store
title: VAS DS
description: Test DS
tags: [data, DS]
timestamp: "2026-11-07T00:00:00+08:00"
id: DS-VAS
perspective: data
hierarchy: DS
layer_scope: system
---
<!-- markdownlint-disable-next-line MD025 -->
# VAS DS
## 关系
- implements_to: MDG-VAS
## 跨视角
## 详细说明
Test.
""")
        data = self.run_cli()
        reverse = [x for x in data['checks'] if x.get('rule') == 'relations.reverse']
        self.assertTrue(any(
            x.get('status') == 'LAYER_CROSS' and '跨层单向关系' in x.get('evidence', '')
            and str(x.get('path') or x.get('object') or '').endswith('DS-VAS.md')
            for x in reverse), reverse or data)
        # 新契约禁止 MDG.implemented_by DS；缺反向边不再当成必选失败。
        self.assertFalse(any(x['rule'] == 'relations.required' and x['status'] == 'FAIL' and 'implemented_by' in x['evidence'] for x in data['checks']))

    def _put_application_tree(self, ms_relations='- implements_to: APP-A'):
        self.put('knowledge/application/SYS-A/SYS-A.md', entity(
            'SYS-A', 'SYS', 'application', 'system',
            relations='- implements_to: SLN-A\n- implemented_by: APP-A'))
        self.put('knowledge/application/SYS-A/APP-A/APP-A.md', entity(
            'APP-A', 'APP', 'application', 'system',
            relations='- implements_to: SYS-A\n- implemented_by: MS-A'))
        self.put('knowledge/application/SYS-A/APP-A/MS-A/MS-A.md', entity(
            'MS-A', 'MS', 'application', 'system', relations=ms_relations))

    def _put_data_tree(self, ent_relations='- implements_to: DS-A'):
        self.put('knowledge/data/MDG-A/DS-A/DS-A.md', entity(
            'DS-A', 'DS', 'data', 'system',
            relations='- implements_to: MDG-A\n- implemented_by: ENT-A'))
        self.put('knowledge/data/MDG-A/DS-A/ENT-A/ENT-A.md', entity(
            'ENT-A', 'ENT', 'data', 'system', relations=ent_relations))

    def test_system_ms_without_implemented_by_is_not_required(self):
        self.config('system')
        self._put_application_tree()
        data = self.run_cli()
        self.assertFalse(any(
            x['rule'] == 'relations.required' and x['status'] == 'FAIL'
            and 'implemented_by' in x.get('evidence', '')
            and str(x.get('object', '')).endswith('MS-A.md')
            for x in data['checks']), data)

    def test_system_ent_without_implemented_by_is_not_required(self):
        self.config('system')
        self._put_data_tree()
        data = self.run_cli()
        self.assertFalse(any(
            x['rule'] == 'relations.required' and x['status'] == 'FAIL'
            and 'implemented_by' in x.get('evidence', '')
            and str(x.get('object', '')).endswith('ENT-A.md')
            for x in data['checks']), data)

    def test_system_ms_cannot_backwrite_application_api(self):
        self.config('system')
        self._put_application_tree('- implements_to: APP-A\n- implemented_by: API-A')
        data = self.run_cli()
        self.assertTrue(any(
            x['rule'] == 'relations.cross_layer_backwrite' and x['status'] == 'FAIL'
            and str(x.get('object', '')).endswith('MS-A.md')
            for x in data['checks']), data)

    def test_system_ent_cannot_backwrite_application_tbl(self):
        self.config('system')
        self._put_data_tree('- implements_to: DS-A\n- implemented_by: TBL-A')
        data = self.run_cli()
        self.assertTrue(any(
            x['rule'] == 'relations.cross_layer_backwrite' and x['status'] == 'FAIL'
            and str(x.get('object', '')).endswith('ENT-A.md')
            for x in data['checks']), data)

    def test_ds_missing_mdg_is_not_a_required_failure(self):
        self.config('system')
        self.put('knowledge/data/MDG-VAS/DS-VAS/DS-VAS.md', """---
type: Data Store
title: VAS DS
description: Test DS
tags: [data, DS]
timestamp: "2026-11-07T00:00:00+08:00"
id: DS-VAS
perspective: data
hierarchy: DS
layer_scope: system
---
<!-- markdownlint-disable-next-line MD025 -->
# VAS DS
## 关系
## 跨视角
## 详细说明
Test.
""")
        data = self.run_cli()
        self.assertFalse(any(x['rule'] == 'relations.required' and x['status'] == 'FAIL' and 'implements_to' in x['evidence'] for x in data['checks']))

    def test_readable_external_missing_entity_is_fail(self):
        self.parent_fixture()
        data=self.run_cli()
        self.assertTrue(any((x['rule'] in ('relations.target','relations.allowed')) and x['status']=='FAIL' and 'TPL-A' in x['evidence'] for x in data['checks']), data)

    def test_cross_library_bsd_child_uses_federated_layer(self):
        business=self.base/'business'
        business.mkdir()
        (business/'.docsconfig').write_text(
            f'AGENT_ROOT={self.base}\nAGENT_DIR=agents\nREPO_DIR=business\nDOC_DIR=docs\nKNOWLEDGE_TYPE=business\n')
        self.put('knowledge-links.yaml', 'links:\n'
                 '  - type: child\n'
                 '    repository: https://github.com/test/business.git\n'
                 '    path: ${WORK_SPACE}/business\n'
                 '    dir: docs\n'
                 '    name: business\n')
        self.put('knowledge/business/BD/BD-A/BD-A.md', entity(
            'BD-A', 'BD', relations='- children: [BSD-A]'))
        # 跨层回写禁则：即使联邦可读到下层 BSD2，公司层 BSD1 仍不得登记 children。
        self.put('knowledge/business/BD/BD-A/BSD-A.md', entity(
            'BSD-A', 'BSD', relations='- parent: BD-A\n- children: [BSD-B]').replace(
                'layer_scope: enterprise\n', 'layer_scope: enterprise\nlevel: 1\n'))
        target=business/'docs/knowledge/business/BSD-A/BSD-B/BSD-B.md'
        target.parent.mkdir(parents=True)
        target.write_text(entity(
            'BSD-B', 'BSD', 'business', 'business', relations='- parent: BSD-A').replace(
                'layer_scope: business\n', 'layer_scope: business\nlevel: 2\n'))
        data=self.run_cli()
        self.assertTrue(any(
            x['rule']=='relations.allowed' and x['status']=='FAIL'
            and '不允许 BSD1.children → BSD2' in x['evidence']
            for x in data['checks']), data)
        # 目标层已从联邦可读范围解析为 BSD2；否则会落 UNVERIFIED 而非上述 FAIL。
        self.assertFalse(any(
            x['rule']=='relations.allowed' and x['status']=='UNVERIFIED' and 'BSD-B' in x['evidence']
            for x in data['checks']), data)




    def test_federation_inputs_are_in_snapshot(self):
        upstream=self.parent_fixture()
        data=self.run_cli()
        self.assertIn(str(self.doc/'knowledge-links.yaml'),data['context']['source_hashes'])
        self.assertIn(str(upstream/'.docsconfig'),data['context']['source_hashes'])
        self.assertIn('external_revisions',data['context'])

    def test_multiple_parents_is_context_failure(self):
        self.parent_fixture()
        p=self.doc/'knowledge-links.yaml'
        p.write_text(p.read_text()+p.read_text().replace('upstream','second'))
        self.assertTrue(self.has(self.run_cli(),'context','FAIL','federation'))

    def test_overview_template_not_an_entity(self):
        self.valid()
        self.put('knowledge/overview/NAME-overview.md','---\ntype: Knowledge Overview\ntitle: Overview\n---\n# Overview\n')
        self.assertFalse(self.has(self.run_cli(),'structure','FAIL'))

    def test_nonknowledge_repository_reference_allowed(self):
        self.valid()
        (self.repo/'README.md').write_text('# Root\n')
        self.put('README.md','# Docs\n[Root](../../README.md#root)\n')
        self.assertFalse(self.has(self.run_cli(),'references','FAIL'))

    def test_calendar_timestamp_invalid(self):
        self.put('knowledge/business/VC-A/VC-A.md',entity().replace('2026-11-07','2026-99-99'))
        self.assertTrue(self.has(self.run_cli(),'structure','FAIL'))

    def test_bad_yaml_and_mapping_are_not_strings(self):
        for value in ['"unterminated','{k: v}','[one, two]','123','true','&anchor text']:
            self.put('knowledge/business/VC-A/VC-A.md',entity().replace('description: Test entity','description: '+value))
            self.assertTrue(self.has(self.run_cli(),'structure','FAIL'),value)

    def test_quoted_comment_and_inline_comment_are_valid(self):
        self.put('knowledge/business/VC-A/VC-A.md',entity().replace('description: Test entity','description: "contains # literally" # comment'))
        self.assertFalse(self.has(self.run_cli(),'structure','FAIL'))

    def test_unreadable_context_content_keeps_json(self):
        self.valid()
        p=self.put('knowledge-links.yaml','temporary')
        p.write_bytes(b'\xff')
        data=self.run_cli()
        self.assertTrue(self.has(data,'context','UNVERIFIED') or self.has(data,'context','FAIL'))

    def test_unreadable_governance_profile_has_no_adoption_check(self):
        self.valid()
        p=self.put('governance/profile.md','temporary')
        p.write_bytes(b'\xff')
        data=self.run_cli()
        self.assertFalse(any(
            item['rule'] in ('context.adoption','context.profile_read')
            for item in data['checks']), data)

    def test_permission_denied_context_keeps_json(self):
        self.valid()
        p=self.put('knowledge-links.yaml','temporary')
        p.chmod(0)
        try:
            if os.access(p,os.R_OK):
                self.skipTest('privileged user bypasses file permissions')
            data=self.run_cli()
            self.assertTrue(any(c['status'] in ('FAIL','UNVERIFIED') for c in data['checks']))
        finally:
            p.chmod(0o600)
            p.write_text('')

    def test_permission_denied_governance_profile_has_no_adoption_check(self):
        self.valid()
        p=self.put('governance/profile.md','temporary')
        p.chmod(0)
        try:
            if os.access(p,os.R_OK):
                self.skipTest('privileged user bypasses file permissions')
            data=self.run_cli()
            self.assertFalse(any(
                item['rule'] in ('context.adoption','context.profile_read')
                for item in data['checks']), data)
        finally:
            p.chmod(0o600)
            p.write_text('')

    def test_shell_payload_in_config_never_executes(self):
        path=self.repo/'.docsconfig'
        path.write_text(path.read_text().replace('custom/docs', '$(touch /tmp/kv-never-execute)'))
        self.assertTrue(self.has(self.run_cli(),'context','FAIL'))
        self.assertFalse(Path('/tmp/kv-never-execute').exists())




if __name__=='__main__':
    unittest.main()
