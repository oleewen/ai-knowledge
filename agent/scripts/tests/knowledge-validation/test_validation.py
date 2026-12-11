"""Real CLI regressions: invalid inputs must never become an empty successful report."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]
CLI = ROOT / 'agent/scripts/tools/validate-knowledge.sh'
BASH = shutil.which('bash')
if Path('/opt/homebrew/bin/bash').exists():
    BASH = '/opt/homebrew/bin/bash'


def entity(eid='VC-A', hierarchy='VC', perspective='business', layer='company', relations='', cross=''):
    types = {'VC': 'Value Chain', 'BD': 'Business Domain', 'CAP': 'Business Capability',
             'MS': 'Microservice', 'API': 'API Endpoint', 'APP': 'Application', 'SYS': 'System', 'TPL': 'Technical Platform', 'PD': 'Product', 'BSD': 'Business Subdomain',
             'DS': 'Data Store', 'ENT': 'Entity', 'TBL': 'Data Table'}
    return f'''---
type: {types[hierarchy]}
title: Example
description: Test entity
tags: [{perspective}, {hierarchy}]
timestamp: "2026-11-07T00:00:00+08:00"
id: {eid}
perspective: {perspective}
hierarchy: {hierarchy}
layer_scope: {layer}
---
<!-- markdownlint-disable-next-line MD025 -->
# Example

## 关系
{relations}
## 跨视角
{cross}
## 详细说明
Test.
'''


def v2_entity(full_id, hierarchy, perspective, layer, relations=''):
    types = {'APP': 'Application', 'MS': 'Microservice', 'API': 'API Endpoint'}
    return f'''---
ontology:
  schema_version: 1
  full_id: "{full_id}"
  type: "{types[hierarchy]}"
  title: Example
  description: Test entity
  tags: [{perspective}, {hierarchy}]
  timestamp: "2026-11-07T00:00:00+08:00"
  hierarchy: {hierarchy}
---
<!-- markdownlint-disable-next-line MD025 -->
# Example

## 关系
{relations}
## 跨视角
## 详细说明
Test.
'''


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='knowledge-validation-')
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.repo = self.base / 'repo'
        self.doc = self.repo / 'custom/docs'
        self.doc.mkdir(parents=True)
        (self.base / 'agents').mkdir()
        (self.base / 'agents/configs').write_text(f'WORK_SPACE={self.base}\n')
        self.config()

    def config(self, layer='company'):
        (self.repo / '.docsconfig').write_text(f'AGENT_ROOT={self.base}\nAGENT_DIR=agents\nREPO_DIR=repo\nDOC_DIR=custom/docs\nKNOWLEDGE_TYPE={layer}\n')

    def put(self, name, text):
        path = self.doc / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def run_cli(self, *args, cwd=None):
        self.assertTrue(CLI.is_file(), 'unified entrypoint is not implemented')
        p = subprocess.run([BASH, str(CLI), '--json', *args], cwd=cwd or self.repo,
                           text=True, capture_output=True, env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
        try:
            data = json.loads(p.stdout)
        except json.JSONDecodeError:
            self.fail(f'not a JSON report: {p.stdout}\n{p.stderr}')
        self.assertEqual(p.returncode, int(any(x['status']=='FAIL' for x in data['checks'])), p.stderr)
        return data

    def has(self, report, domain, status, rule=None):
        return any(x['domain']==domain and x['status']==status and (rule is None or rule in x['rule']) for x in report['checks'])

    def valid(self):
        return self.put('knowledge/business/VC-A/VC-A.md', entity())

    def test_rule_baseline_uses_schema_ssot(self):
        self.valid()
        data = self.run_cli()
        files = set(data['context']['rules']['files'])
        schema = str((ROOT/'agent/semantics/ontology/schema.json').resolve())
        self.assertIn(schema, files)
        for old in (
            ROOT/'agent/semantics/governance/governance.md',
            ROOT/'agent/semantics/schema/relations.md',
            ROOT/'agent/semantics/schema/perspective-meta.md',
        ):
            self.assertNotIn(str(old.resolve()), files)

    def test_arbitrary_doc_dir_and_read_only_snapshot(self):
        path = self.valid()
        before = {str(p):p.read_bytes() for p in self.base.rglob('*') if p.is_file()}
        data = self.run_cli(cwd=path.parent)
        self.assertEqual(data['context']['layer'], 'company')
        self.assertEqual(data['context']['bundle'], str(self.doc))
        self.assertTrue(self.has(data, 'structure', 'PASS'))
        self.assertFalse(any(x['domain'] == 'facts' for x in data['checks']))
        self.assertFalse(any(x['rule'] == 'facts.review' for x in data['checks']))
        self.assertNotEqual(data['status'], 'PASS')
        self.assertTrue(data['context']['rules']['files'])
        self.assertEqual(before, {str(p):p.read_bytes() for p in self.base.rglob('*') if p.is_file()})

    def test_fact_status_is_not_a_core_profile_field(self):
        self.put('knowledge/business/VC-A/VC-A.md', entity().replace(
            'layer_scope: company\n',
            'layer_scope: company\nfact_status: unknown\n'))
        data = self.run_cli()
        self.assertFalse(any(
            item['domain'] == 'structure' and item['status'] == 'FAIL'
            and 'fact_status' in item['evidence']
            for item in data['checks']), data)
        self.assertFalse(any(item['domain'] == 'facts' for item in data['checks']), data)

    def test_unified_report_has_no_post_hoc_facts_domain(self):
        self.valid()
        data = self.run_cli()
        self.assertFalse(any(item['domain'] == 'facts' for item in data['checks']), data)
        self.assertFalse(any(item['rule'].startswith('facts.') for item in data['checks']), data)

    def test_missing_config_is_json_failure(self):
        self.assertTrue(self.has(self.run_cli(cwd=self.base), 'context', 'FAIL'))

    def test_meta_infers_layer_from_docs_dir(self):
        self.config('meta')
        self.assertTrue(self.has(self.run_cli(), 'context', 'FAIL'))
        company = self.repo/'custom/company/knowledge/business/VC-A'
        company.mkdir(parents=True)
        (company/'VC-A.md').write_text(entity())
        self.assertFalse(self.has(self.run_cli('--bundle','custom/company'), 'context','FAIL'))

    def test_missing_or_wrong_type_and_id_are_not_skipped(self):
        for change in [('type: Value Chain\n',''), ('type: Value Chain','type: typo'), ('id: VC-A\n','')]:
            self.put('knowledge/business/VC-A/VC-A.md', entity().replace(*change))
            data=self.run_cli()
            self.assertTrue(self.has(data,'structure','FAIL'))
            self.assertTrue(self.has(data,'relations','NOT_RUN'))

    def test_navigation_and_governance_not_entities(self):
        self.valid()
        self.put('governance/profile.md','# Profile\n待迁移。\n')
        self.put('knowledge/business/README.md','# Navigation\n')
        self.assertFalse(self.has(self.run_cli(),'structure','FAIL'))

    def test_wrong_logical_layer_and_escape_fail(self):
        self.valid()
        self.assertTrue(self.has(self.run_cli('--layer','solution'),'context','FAIL'))
        self.assertTrue(self.has(self.run_cli('--bundle','../'),'context','FAIL'))
        self.assertTrue(self.has(self.run_cli('--file','../../outside.md'),'context','FAIL'))

    def test_local_scope_never_claims_global_uniqueness(self):
        path=self.valid()
        data=self.run_cli('--file',str(path))
        self.assertTrue(self.has(data,'identity','UNVERIFIED'))
        self.assertTrue(data['context']['selection']['partial'])

    def test_missing_file_selection_is_failure(self):
        self.valid()
        self.assertTrue(self.has(self.run_cli('--file',str(self.doc/'gone.md')),'context','FAIL'))

    def test_reference_links_and_anchor_failures(self):
        self.valid()
        self.put('README.md','# Index\n[broken][x]\n\n[x]: missing.md#absent\n')
        self.assertTrue(self.has(self.run_cli(),'references','FAIL'))
        self.put('README.md','# Index\n[bad](#absent)\n')
        self.assertTrue(self.has(self.run_cli(),'references','FAIL'))
        self.put('README.md','# Index\n[ok](#index)\n`[code](gone.md)`\n<!-- [comment](gone.md) -->\n')
        self.assertFalse(self.has(self.run_cli(),'references','FAIL'))

    def test_scoped_identity_does_not_false_duplicate(self):
        self.config('system')
        for app in ['APP-A','APP-B']:
            self.put(f'knowledge/application/SYS-A/{app}/MS-X/MS-X.md',entity('MS-X','MS','application','system', '- implements_to: '+app+'\n- implemented_by: API-X'))
        data=self.run_cli()
        self.assertTrue(self.has(data,'identity','UNVERIFIED'))
        self.assertFalse(self.has(data,'identity','FAIL'))

    def test_duplicate_identity_fails(self):
        self.valid()
        self.put('knowledge/business/VC-B/VC-A.md',entity())
        self.assertTrue(self.has(self.run_cli(),'identity','FAIL'))

    def test_illegal_relation_and_missing_reverse(self):
        self.valid()
        self.put('knowledge/business/VC-A/CAP/CAP-A.md',entity('CAP-A','CAP',relations='- implements_to: VC-A'))
        self.assertTrue(self.has(self.run_cli(),'relations','FAIL','reverse'))
        self.put('knowledge/business/VC-A/CAP/CAP-A.md',entity('CAP-A','CAP',relations='- implements_to: TPL-A'))
        self.assertTrue(self.has(self.run_cli(),'relations','FAIL','allowed'))

    def test_required_relation_missing(self):
        self.put('knowledge/business/VC-A/CAP/CAP-A.md',entity('CAP-A','CAP'))
        self.assertTrue(self.has(self.run_cli(),'relations','FAIL','required'))

    def test_local_missing_target_is_failure(self):
        self.put('knowledge/business/VC-A/CAP/CAP-A.md',entity('CAP-A','CAP',relations='- implements_to: VC-A'))
        self.assertTrue(self.has(self.run_cli(),'relations','FAIL','target'))

    def test_explicit_tbd_missing_target_is_unverified(self):
        self.put('knowledge/business/VC-A/CAP/CAP-A.md',entity(
            'CAP-A','CAP',relations='- implements_to: VC-TBD-A'))
        data=self.run_cli()
        self.assertTrue(any(
            x['rule']=='relations.target' and x['status']=='UNVERIFIED' and 'VC-TBD-A' in x['evidence']
            for x in data['checks']))
        self.assertFalse(self.has(data,'relations','FAIL','target'))

    def test_external_missing_source_is_unverified(self):
        self.config('system')
        self.put('knowledge/application/SYS-A/SYS-A.md',entity('SYS-A','SYS','application','system','- implements_to: SLN-A\n- implemented_by: APP-A'))
        data=self.run_cli()
        self.assertTrue(self.has(data,'relations','UNVERIFIED','target'))

    def test_meta_reference_whitelist(self):
        self.valid()
        (self.doc/'.agents').symlink_to(ROOT/'agent',target_is_directory=True)
        self.put('knowledge/business/README.md','# Business\n[meta](../../.agents/semantics/schema/perspective-meta.md#业务视角)\n')
        self.assertFalse(self.has(self.run_cli(),'references','FAIL'))

    def test_numeric_title_is_not_a_string(self):
        self.put('knowledge/business/VC-A/VC-A.md',entity().replace('title: Example','title: 123').replace('# Example','# 123'))
        self.assertTrue(self.has(self.run_cli(),'structure','FAIL'))

    def test_link_label_must_match_target_identity(self):
        self.valid()
        self.put('knowledge/business/VC-B/VC-B.md',entity('VC-B'))
        self.put('knowledge/business/VC-A/CAP/CAP-A.md',entity('CAP-A','CAP',relations='- implements_to: [VC-A](../../VC-B/VC-B.md)'))
        self.assertTrue(self.has(self.run_cli(),'relations','FAIL','link_identity'))

    def test_relation_id_in_code_example_is_ignored(self):
        self.valid()
        path=self.put('knowledge/business/VC-A/CAP/CAP-A.md',entity('CAP-A','CAP',relations='```yaml\n- implements_to: VC-A\n```'))
        self.assertTrue(self.has(self.run_cli(),'relations','FAIL','required'))

    def test_two_composition_parents_fail(self):
        self.valid()
        self.put('knowledge/business/VC-B/VC-B.md',entity('VC-B'))
        self.put('knowledge/business/VC-A/CAP/CAP-A.md',entity('CAP-A','CAP',relations='- implements_to:\n  - VC-A\n  - VC-B'))
        self.assertTrue(self.has(self.run_cli(),'relations','FAIL','cardinality'))

    def test_v2_profile_full_id_and_path_round_trip(self):
        self.config('system')
        self.put('knowledge/application/SYS-A/APP-A/APP-A.md', v2_entity('APP-A', 'APP', 'application', 'system'))
        self.put(
            'knowledge/application/SYS-A/APP-A/MS-A/MS-A.md',
            v2_entity('APP-A/MS-A', 'MS', 'application', 'system', '- implements_to: APP-A'),
        )
        data = self.run_cli()
        identities = {(row['id'], row['full_id'], row['status']) for row in data['context']['identities']}
        self.assertIn(('APP-A', 'APP-A', 'PASS'), identities)
        self.assertIn(('MS-A', 'APP-A/MS-A', 'PASS'), identities)
        layout_pass = [
            item for item in data['checks']
            if item['domain'] == 'structure' and item['status'] == 'PASS'
            and item['rule'] == 'structure.layout'
        ]
        self.assertEqual(len(layout_pass), 2, layout_pass)
        self.assertFalse(self.has(data, 'structure', 'FAIL', 'structure.layout'))

    def test_v2_unknown_host_is_unverified(self):
        self.config('system')
        self.put(
            'knowledge/application/SYS-MISSING/APP-MISSING/MS-A/MS-A.md',
            v2_entity('APP-MISSING/MS-A', 'MS', 'application', 'system', '- implements_to: APP-MISSING'),
        )
        data = self.run_cli()
        self.assertTrue(self.has(data, 'identity', 'UNVERIFIED'))
        self.assertFalse(self.has(data, 'identity', 'FAIL'))

    def test_legacy_z_timestamp_keeps_frozen_v1_semantics(self):
        """flat v1 R9 is frozen at +08:00; Z must not silently pass."""
        self.valid()
        path = self.doc / 'knowledge/business/VC-A/VC-A.md'
        path.write_text(path.read_text().replace(
            '2026-11-07T00:00:00+08:00', '2026-11-07T00:00:00Z'
        ))
        data = self.run_cli()
        self.assertTrue(self.has(data, 'structure', 'FAIL', 'structure.profile'))

    def test_v2_z_timestamp_follows_schema_timezone_forms(self):
        self.config('system')
        self.put(
            'knowledge/application/SYS-A/APP-A/APP-A.md',
            v2_entity('APP-A', 'APP', 'application', 'system').replace(
                '2026-11-07T00:00:00+08:00', '2026-11-07T00:00:00Z'
            ),
        )
        data = self.run_cli()
        self.assertFalse(self.has(data, 'structure', 'FAIL', 'structure.profile'))

    def test_v2_nested_id_is_forbidden(self):
        self.config('system')
        self.put(
            'knowledge/application/SYS-A/APP-A/APP-A.md',
            v2_entity('APP-A', 'APP', 'application', 'system').replace(
                '  hierarchy: APP\n', '  hierarchy: APP\n  id: APP-A\n'
            ),
        )
        self.assertTrue(self.has(self.run_cli(), 'structure', 'FAIL'))

    def test_bad_frontmatter_type_does_not_crash(self):
        self.put('knowledge/business/VC-A/VC-A.md',entity().replace('hierarchy: VC','hierarchy: [VC]'))
        self.assertTrue(self.has(self.run_cli(),'structure','FAIL'))

    def test_legacy_okf_entry_runs_shared_checks(self):
        (self.doc/'agents').symlink_to(ROOT/'agent',target_is_directory=True)
        self.put('knowledge/business/VC-A/VC-A.md',entity().replace('type: Value Chain','type: typo'))
        result=subprocess.run([BASH,str(ROOT/'agent/skills/docs-okf/scripts/okf-validate.sh'),'--knowledge','custom/docs/knowledge'],cwd=self.repo,text=True,capture_output=True)
        self.assertNotEqual(result.returncode,0,result.stdout)
        self.assertIn('structure.profile',result.stdout+result.stderr)

    def test_null_tags_keeps_structured_failure(self):
        self.put('knowledge/business/VC-A/VC-A.md',entity().replace('tags: [business, VC]','tags: null'))
        self.assertTrue(self.has(self.run_cli(),'structure','FAIL'))

    def test_qualified_identity_stays_atomic(self):
        self.config('system')
        self.put('knowledge/application/SYS-A/APP-A/APP-A.md',entity('APP-A','APP','application','system','- implements_to: SYS-A\n- implemented_by: APP-A/MS-X'))
        data=self.run_cli()
        self.assertTrue(self.has(data,'relations','UNVERIFIED'))
        self.assertFalse(self.has(data,'relations','FAIL','allowed'))

    def test_wrong_perspective_directory_cannot_hide_entity(self):
        self.put('knowledge/busines/VC-A/VC-A.md',entity())
        self.assertTrue(self.has(self.run_cli(),'structure','FAIL'))

    def test_directory_host_must_match_declared_parent(self):
        self.valid()
        self.put('knowledge/business/VC-B/VC-B.md',entity('VC-B',relations='- implemented_by: CAP-A'))
        self.put('knowledge/business/VC-A/CAP/CAP-A.md',entity('CAP-A','CAP',relations='- implements_to: VC-B'))
        self.assertTrue(self.has(self.run_cli(),'structure','FAIL','layout'))

    def parent_fixture(self):
        self.config('solution')
        upstream=self.base/'upstream'
        upstream.mkdir()
        (upstream/'.docsconfig').write_text(f'AGENT_ROOT={self.base}\nAGENT_DIR=agents\nREPO_DIR=upstream\nDOC_DIR=docs\nKNOWLEDGE_TYPE=company\n')
        (upstream/'docs').mkdir()
        self.put('knowledge-links.yaml','- type: parent\n  name: upstream\n  repository: https://github.com/test/upstream.git\n  path: ${WORK_SPACE}/upstream\n  dir: docs\n')
        self.put('knowledge/technical/TS-A.md',"""---
type: Technical Service
title: Service
description: Test
tags: [technical, TS]
timestamp: "2026-11-07T00:00:00+08:00"
id: TS-A
perspective: technical
hierarchy: TS
layer_scope: solution
---
<!-- markdownlint-disable-next-line MD025 -->
# Service
## 关系
- implements_to: TPL-A
- implemented_by: MW-A
## 跨视角
## 详细说明
Test
""")
        return upstream

    def test_mdg_without_ds_is_valid(self):
        self.config('solution')
        self.put('knowledge/data/MDG-VAS.md', """---
type: Master Data Domain
title: VAS
description: Test MDG
tags: [data, MDG]
timestamp: "2026-11-07T00:00:00+08:00"
id: MDG-VAS
perspective: data
hierarchy: MDG
layer_scope: solution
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

    def test_ds_requires_mdg_without_mdg_reverse(self):
        # MDG 首次定义在 solution；系统库 DS 单侧 implements_to，不要求 MDG 回写。
        self.config('system')
        solution = self.base / 'solution'
        solution.mkdir()
        (solution / '.docsconfig').write_text(
            f'AGENT_ROOT={self.base}\nAGENT_DIR=agents\nREPO_DIR=solution\nDOC_DIR=docs\nKNOWLEDGE_TYPE=solution\n')
        (solution / 'docs/knowledge/data').mkdir(parents=True)
        (solution / 'docs/knowledge/data/MDG-VAS.md').write_text("""---
type: Master Data Domain
title: VAS
description: Test MDG
tags: [data, MDG]
timestamp: "2026-11-07T00:00:00+08:00"
id: MDG-VAS
perspective: data
hierarchy: MDG
layer_scope: solution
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
                 '    repository: https://github.com/test/solution.git\n'
                 '    path: ${WORK_SPACE}/solution\n'
                 '    dir: docs\n'
                 '    name: solution\n')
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
        self.assertTrue(any(x['rule'] == 'relations.required' and x['status'] == 'FAIL' and 'implemented_by' in x['evidence'] for x in data['checks']))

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

    def test_ds_missing_mdg_is_fail(self):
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
        self.assertTrue(any(x['rule'] == 'relations.required' and x['status'] == 'FAIL' and 'implements_to' in x['evidence'] for x in data['checks']))

    def test_readable_external_missing_entity_is_fail(self):
        self.parent_fixture()
        data=self.run_cli()
        self.assertTrue(any(x['rule']=='relations.target' and x['status']=='FAIL' and 'TPL-A' in x['evidence'] for x in data['checks']))

    def test_cross_library_bsd_child_uses_federated_layer(self):
        solution=self.base/'solution'
        solution.mkdir()
        (solution/'.docsconfig').write_text(
            f'AGENT_ROOT={self.base}\nAGENT_DIR=agents\nREPO_DIR=solution\nDOC_DIR=docs\nKNOWLEDGE_TYPE=solution\n')
        self.put('knowledge-links.yaml', 'links:\n'
                 '  - type: child\n'
                 '    repository: https://github.com/test/solution.git\n'
                 '    path: ${WORK_SPACE}/solution\n'
                 '    dir: docs\n'
                 '    name: solution\n')
        self.put('knowledge/business/BD/BD-A/BD-A.md', entity(
            'BD-A', 'BD', relations='- children: [BSD-A]'))
        # 跨层回写禁则：即使联邦可读到下层 BSD2，公司层 BSD1 仍不得登记 children。
        self.put('knowledge/business/BD/BD-A/BSD-A.md', entity(
            'BSD-A', 'BSD', relations='- parent: BD-A\n- children: [BSD-B]').replace(
                'layer_scope: company\n', 'layer_scope: company\nlevel: 1\n'))
        target=solution/'docs/knowledge/business/BSD-A/BSD-B/BSD-B.md'
        target.parent.mkdir(parents=True)
        target.write_text(entity(
            'BSD-B', 'BSD', 'business', 'solution', relations='- parent: BSD-A').replace(
                'layer_scope: solution\n', 'layer_scope: solution\nlevel: 2\n'))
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

    def test_meta_refresh_requires_context_before_writing(self):
        self.config('meta'); self.valid()
        (self.doc/'agents').symlink_to(ROOT/'agent',target_is_directory=True)
        before={str(p):p.read_bytes() for p in self.doc.rglob('*.md')}
        result=subprocess.run([BASH,str(ROOT/'agent/skills/docs-okf/scripts/okf-refresh.sh'),'--docs-dir','custom/docs'],cwd=self.repo,text=True,capture_output=True)
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(before,{str(p):p.read_bytes() for p in self.doc.rglob('*.md')})
        self.assertFalse((self.doc/'index.md').exists())
        self.assertFalse((self.doc/'viz.html').exists())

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
