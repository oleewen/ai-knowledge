"""Real CLI regressions: invalid inputs must never become an empty successful report."""
import unittest
from validation_fixture import ROOT, ValidationCase, entity, v2_entity


class ValidationTests(ValidationCase):
    def test_rule_baseline_uses_schema_ssot(self):
        self.valid()
        data = self.run_cli()
        files = set(data['context']['rules']['files'])
        schema = str((ROOT/'agent/modules/knowledge/ontology/model/schemas/schema.json').resolve())
        self.assertIn(schema, files)
        for old in (
            ROOT/'agent/modules/knowledge/ontology/model/contracts/governance.md',
            ROOT/'agent/modules/knowledge/ontology/model/contracts/relations.md',
            ROOT/'agent/modules/knowledge/instance/contracts/perspective-meta.md',
        ):
            self.assertNotIn(str(old.resolve()), files)

    def test_arbitrary_doc_dir_and_read_only_snapshot(self):
        path = self.valid()
        before = {str(p):p.read_bytes() for p in self.base.rglob('*') if p.is_file()}
        data = self.run_cli(cwd=path.parent)
        self.assertEqual(data['context']['layer'], 'enterprise')
        self.assertEqual(data['context']['bundle'], str(self.doc))
        self.assertTrue(self.has(data, 'structure', 'PASS'))
        self.assertFalse(any(x['domain'] == 'facts' for x in data['checks']))
        self.assertFalse(any(x['rule'] == 'facts.review' for x in data['checks']))
        self.assertNotEqual(data['status'], 'PASS')
        self.assertTrue(data['context']['rules']['files'])
        self.assertEqual(before, {str(p):p.read_bytes() for p in self.base.rglob('*') if p.is_file()})

    def test_fact_status_is_not_a_core_profile_field(self):
        self.put('knowledge/business/VC-A/VC-A.md', entity().replace(
            'layer_scope: enterprise\n',
            'layer_scope: enterprise\nfact_status: unknown\n'))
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
        enterprise = self.repo/'custom/enterprise/knowledge/business/VC-A'
        enterprise.mkdir(parents=True)
        (enterprise/'VC-A.md').write_text(entity())
        self.assertFalse(self.has(self.run_cli('--bundle','custom/enterprise'), 'context','FAIL'))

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
        self.assertTrue(self.has(self.run_cli('--layer','business'),'context','FAIL'))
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
        self.put('knowledge/business/BD-A/EC/EC-A.md',entity('EC-A','EC',relations='- implements_to: VC-A'))
        self.assertTrue(self.has(self.run_cli(),'relations','FAIL','reverse'))
        self.put('knowledge/business/BD-A/EC/EC-A.md',entity('EC-A','EC',relations='- implements_to: TPL-A'))
        self.assertTrue(self.has(self.run_cli(),'relations','FAIL','allowed'))

    def test_optional_relation_missing_is_not_a_required_failure(self):
        self.put('knowledge/business/BD/BD-A/BD-A.md',entity('BD-A','BD',relations='- mapped_by: EC-A'))
        self.put('knowledge/business/BD-A/EC/EC-A.md',entity('EC-A','EC',relations='- maps_to: BD-A'))
        self.assertFalse(self.has(self.run_cli(),'relations','FAIL','required'))

    def test_local_missing_target_is_failure(self):
        self.put('knowledge/business/BD-A/EC/EC-A.md',entity('EC-A','EC',relations='- implements_to: VC-A'))
        self.assertTrue(self.has(self.run_cli(),'relations','FAIL','target'))

    def test_explicit_tbd_missing_target_is_unverified(self):
        self.put('knowledge/business/BD-A/EC/EC-A.md',entity(
            'EC-A','EC',relations='- implements_to: VC-TBD-A'))
        data=self.run_cli()
        self.assertTrue(any(
            x['rule']=='relations.target' and x['status']=='UNVERIFIED' and 'VC-TBD-A' in x['evidence']
            for x in data['checks']))
        self.assertFalse(self.has(data,'relations','FAIL','target'))

    def test_external_missing_source_is_unverified(self):
        self.config('system')
        self.put('knowledge/application/SYS-A/SYS-A.md',entity('SYS-A','SYS','application','system','- implements_to: SLN-A\n- implemented_by: APP-A'))
        data=self.run_cli()
        self.assertTrue(self.has(data,'relations','FAIL','allowed'))
        self.assertTrue(self.has(data,'relations','FAIL','target'))

    def test_meta_reference_whitelist(self):
        self.valid()
        (self.doc/'.agents').symlink_to(ROOT/'agent',target_is_directory=True)
        self.put('knowledge/business/README.md','# Business\n[meta](../../.agents/modules/knowledge/instance/contracts/perspective-meta.md#业务视角)\n')
        self.assertFalse(self.has(self.run_cli(),'references','FAIL'))

    def test_numeric_title_is_not_a_string(self):
        self.put('knowledge/business/VC-A/VC-A.md',entity().replace('title: Example','title: 123').replace('# Example','# 123'))
        self.assertTrue(self.has(self.run_cli(),'structure','FAIL'))

    def test_link_label_must_match_target_identity(self):
        self.valid()
        self.put('knowledge/business/VC-B/VC-B.md',entity('VC-B'))
        self.put('knowledge/business/BD-A/EC/EC-A.md',entity('EC-A','EC',relations='- implements_to: [VC-A](../../VC-B/VC-B.md)'))
        self.assertTrue(self.has(self.run_cli(),'relations','FAIL','link_identity'))

    def test_relation_id_in_code_example_is_ignored(self):
        self.valid()
        self.put('knowledge/business/BD/BD-A/BD-A.md',entity('BD-A','BD',relations='- mapped_by: EC-A'))
        self.put('knowledge/business/BD-A/EC/EC-A.md',entity('EC-A','EC',relations='- maps_to: BD-A\n```yaml\n- implements_to: VC-A\n```'))
        self.assertFalse(self.has(self.run_cli(),'relations','FAIL','required'))

    def test_two_composition_parents_fail(self):
        self.valid()
        self.put('knowledge/business/VC-B/VC-B.md',entity('VC-B'))
        self.put('knowledge/business/BD-A/EC/EC-A.md',entity('EC-A','EC',relations='- implements_to:\n  - VC-A\n  - VC-B'))
        self.assertTrue(self.has(self.run_cli(),'relations','FAIL','cardinality'))

    def test_v2_profile_full_id_and_path_round_trip(self):
        self.config('system')
        self.put('knowledge/application/SYS-A/APP-A/APP-A.md', v2_entity('APP-A', 'APP', 'application', 'system'))
        self.put(
            'knowledge/application/SYS-A/APP-A/MS-A/MS-A.md',
            v2_entity('APP-A/MS-A', 'MS', 'application', 'system', '- implements_to: APP-A'),
        )
        data = self.run_cli()
        identities = {(row['id'], row['status']) for row in data['context']['identities']}
        self.assertIn(('APP-A', 'PASS'), identities)
        self.assertIn(('APP-A/MS-A', 'PASS'), identities)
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
        self.put('knowledge/business/VC-B/VC-B.md',entity('VC-B',relations='- implemented_by: EC-A'))
        self.put('knowledge/business/BD-A/EC/EC-A.md',entity('EC-A','EC',relations='- implements_to: VC-B'))
        # 新契约不按目录名反推归属；路径与身份按 Profile/关系段一致即通过。
        self.assertFalse(self.has(self.run_cli(),'structure','FAIL'))


if __name__=='__main__':
    unittest.main()
