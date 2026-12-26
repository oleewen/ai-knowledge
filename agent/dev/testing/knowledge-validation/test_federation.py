"""Read-only federation traversal and consumer coverage regressions."""
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest

from test_identity import ROOT, record
from test_validation import entity

os.environ['KNOWLEDGE_VALIDATION_BASH']='/opt/homebrew/bin/bash'


class FederationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name).resolve()
        (self.base/'agents').mkdir()
        (self.base/'agents/configs').write_text(f'WORK_SPACE={self.base}\n')
        self.solution=self.repo('consumer','business')
        self.system=self.repo('provider','system')
        self.put(self.system,'SYS-A','SYS','application','system','- implements_to: BU-A\n- implemented_by: APP-A')
        self.client=self.repo('client','system')
        self.put(self.system,'SC-A','SC','application','system')
        self.put(self.client,'SC-B','SC','application','system','','- uses_to: SC-A')

    def repo(self,name,layer):
        root=self.base/name; (root/'docs').mkdir(parents=True)
        (root/'.docsconfig').write_text(f'AGENT_ROOT={self.base}\nAGENT_DIR=agents\nREPO_DIR={name}\nDOC_DIR=docs\nKNOWLEDGE_TYPE={layer}\n')
        return root/'docs'

    def put(self,root,eid,hierarchy,perspective,layer,relations='',cross=''):
        p=root/'knowledge'/perspective/(eid+'.md'); p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(entity(eid,hierarchy,perspective,layer,relations,cross)); return p

    def link(self,kind,name,layer=None,ids=None):
        s=f'  - type: {kind}\n    repository: https://github.com/test/{name}.git\n    path: ${{WORK_SPACE}}/{name}\n    dir: docs\n    name: {name}\n'
        if layer: s+=f'    target_layer: {layer}\n'
        if ids: s+='    entity_ids: ['+', '.join(ids)+']\n'
        return s

    def world(self,root=None,consumers=()):
        self.assertIsNotNone(importlib.util.find_spec('knowledge_validation.federation'),'federation reader missing')
        from knowledge_validation.federation import World
        from knowledge_validation.context import Snapshot
        return World(root or self.client, 'system', consumers, Snapshot())

    def test_dependency_and_single_sided_consumption(self):
        (self.client/'knowledge-links.yaml').write_text('links:\n'+self.link('dependency','provider','system',['SC-A']))
        before={str(p):p.read_bytes() for p in self.base.rglob('*') if p.is_file()}
        world=self.world()
        from knowledge_validation.view import enrich_graph
        graph=enrich_graph(dict(concepts={}, edges=[]), self.client, world)
        self.assertEqual(1, len([e for e in graph["edges"] if e["relation"]=="uses_to"]))
        from knowledge_validation.core import validate
        checks=validate(self.client)["checks"]
        self.assertFalse([c for c in checks if c["rule"]=="relations.reverse" and c["status"]=="FAIL"])
        edges=world.consumption()
        self.assertEqual([(e['source'],e['target'],e['status']) for e in edges],[('SC-B','SC-A','PASS')])
        self.assertEqual(before,{str(p):p.read_bytes() for p in self.base.rglob('*') if p.is_file()})

    def test_child_recursion_and_revisit_do_not_duplicate_consumers(self):
        company=self.repo('company','enterprise')
        (company/'knowledge-links.yaml').write_text('links:\n'+self.link('child','consumer'))
        (self.solution/'knowledge-links.yaml').write_text('links:\n'+self.link('parent','company')+self.link('child','provider')+self.link('child','client'))
        world=self.world(self.system,[company,self.solution])
        self.assertEqual(len(world.consumption()),1)
        self.assertEqual(len([c for c in world.coverage if c['root']==str(self.solution) and c['status']=='PASS']),1)

    def test_duplicate_dependency_mapping_blocks_even_when_one_offline(self):
        (self.client/'knowledge-links.yaml').write_text('links:\n'+self.link('dependency','provider','system',['SC-A'])+self.link('dependency','offline','system',['SC-A']))
        world=self.world()
        self.assertTrue(any(i['status']=='FAIL' and '重复' in i['evidence'] for i in world.issues))
        self.assertNotEqual(world.consumption()[0]['status'],'PASS')

    def test_offline_and_wrong_layer_are_explicit(self):
        (self.client/'knowledge-links.yaml').write_text('links:\n'+self.link('dependency','offline','system',['SC-A']))
        world=self.world()
        self.assertEqual(world.consumption()[0]['status'],'UNVERIFIED')
        (self.client/'knowledge-links.yaml').write_text('links:\n'+self.link('dependency','provider','enterprise',['SC-A']))
        self.assertTrue(any(i['status']=='FAIL' for i in self.world().issues))

    def test_dependency_parser_rejects_bad_lists_and_path_escape(self):
        for ids in ('[]','[SYS-A, SYS-A]','SYS-A','[42]'):
            (self.client/'knowledge-links.yaml').write_text('links:\n'+self.link('dependency','provider','system')+f'    entity_ids: {ids}\n')
            self.assertTrue(any(i['status']=='FAIL' for i in self.world().issues),ids)
        (self.client/'knowledge-links.yaml').write_text('links:\n'+self.link('dependency','../escape','system',['SC-A']))
        self.assertTrue(any(i['status']=='FAIL' for i in self.world().issues))

    def test_each_registration_layer_checked_before_dedup(self):
        (self.client/'knowledge-links.yaml').write_text('links:\n'+self.link('dependency','provider','system',['SC-A'])+self.link('dependency','provider','application',['API-001']))
        self.assertTrue(any(i['status']=='FAIL' for i in self.world().issues))

    def test_explicit_offline_dependency_never_falls_back_to_consumer_roots(self):
        (self.client/'knowledge-links.yaml').write_text('links:\n'+self.link('dependency','offline','system',['SC-A']))
        self.assertEqual(self.world(consumers=[self.system]).consumption()[0]['status'],'UNVERIFIED')

    def test_cross_layer_index_keeps_homonyms_and_full_identity(self):
        from knowledge_validation import links as federation_links
        self.put(self.system,'APP-A','APP','application','system','- implements_to: SYS-A')
        self.put(self.system,'APP-B','APP','application','system','- implements_to: SYS-A')
        for app in ('APP-A','APP-B'):
            path=self.system/'knowledge/application'/app/'MS-Q/MS-Q.md'
            path.parent.mkdir(parents=True)
            path.write_text(entity('MS-Q','MS','application','system','- implements_to: '+app))
        index=federation_links._index_concepts(self.system)
        self.assertIn('APP-A/MS-Q',index)
        self.assertIn('APP-B/MS-Q',index)
        self.assertNotIn('MS-Q',index)

    def test_consumer_upgrade_does_not_reregister_dependency(self):
        company=self.repo('company','enterprise')
        self.repo('other','system')
        (self.system/'knowledge-links.yaml').write_text('links:\n'+self.link('parent','consumer'))
        (company/'knowledge-links.yaml').write_text('links:\n'+self.link('child','consumer'))
        (self.solution/'knowledge-links.yaml').write_text('links:\n'+self.link('dependency','other','system',['SYS-B']))
        world=self.world(self.system,[company])
        self.assertFalse(any('重复' in i['evidence'] for i in world.issues))

    def test_unified_cli_consumption_and_migration_are_single_json_read_only(self):
        import json, subprocess
        self.put(self.system,'APP-A','APP','application','system','- implements_to: SYS-A')
        self.put(self.system,'APP-B','APP','application','system','- implements_to: SYS-A')
        self.put(self.system,'MS-Q','MS','application','system','- implements_to: APP-A')
        (self.client/'knowledge-links.yaml').write_text('links:\n'+self.link('dependency','provider','system',['SC-A']))
        before={str(p):p.read_bytes() for p in self.base.rglob('*') if p.is_file()}
        proc=subprocess.run(['/opt/homebrew/bin/bash',str(ROOT/'agent/dev/tooling/tools/validate-knowledge.sh'),
                             '--json','--consumer-root',str(self.client),
                             '--move-identity','APP-A/MS-Q','--to-owner','APP-B'],cwd=self.system,text=True,capture_output=True)
        data=json.loads(proc.stdout)
        self.assertEqual(data['context']['consumption'][0]['status'],'PASS')
        self.assertEqual(data['context']['migration']['changes'][0]['to_identity'],'APP-B/MS-Q')
        expected = 1 if data['summary']['FAIL'] else 2 if data['summary'].get('UNVERIFIED') or data['summary'].get('NOT_RUN') or data.get('status') in ('INCOMPLETE','NOT_RUN') else 0
        self.assertEqual(proc.returncode, expected)
        self.assertEqual(before,{str(p):p.read_bytes() for p in self.base.rglob('*') if p.is_file()})

    def test_verified_legacy_api_and_homonyms_in_new_layout(self):
        from knowledge_validation.core import validate
        app=self.repo('application','application')
        (app/'knowledge-links.yaml').write_text('links:\n'+self.link('parent','provider'))
        for name in ('APP-A','APP-B'):
            self.put(self.system,name,'APP','application','system','- implements_to: SYS-A')
            p=self.system/'knowledge/application/SYS-A'/name/'MS-Q/MS-Q.md'
            p.parent.mkdir(parents=True)
            p.write_text(entity('MS-Q','MS','application','system','- implements_to: '+name))
            p=app/'knowledge/application'/name/'MS-Q/API-001/API-001.md'
            p.parent.mkdir(parents=True)
            p.write_text(entity('API-001','API','application','application','- implements_to: '+name+'/MS-Q'))
        data=validate(app)
        self.assertFalse(any(x['status']=='FAIL' and x['domain'] in ('identity','structure') for x in data['checks']),data['checks'])
        self.assertEqual(len([r for r in data['context']['identities'] if r['id'] and r['id'].endswith('API-001')]),2)
        path=app/'knowledge/application/APP-A/MS-Q/API-001/API-001.md'
        legacy=app/'knowledge/application/MS-Q/API-001.md';legacy.parent.mkdir(parents=True)
        path.rename(legacy)
        data=validate(app)
        self.assertFalse(any(x['status']=='FAIL' and x['rule']=='structure.layout' for x in data['checks']))

    def test_http_label_identity_cannot_point_at_other_app_service(self):
        from knowledge_validation.core import validate
        app=self.repo('application','application')
        (app/'knowledge-links.yaml').write_text('links:\n'+self.link('parent','provider'))
        for name in ('APP-A','APP-B'):
            self.put(self.system,name,'APP','application','system','- implements_to: SYS-A')
            p=self.system/'knowledge/application/SYS-A'/name/'MS-Q/MS-Q.md'
            p.parent.mkdir(parents=True)
            p.write_text(entity('MS-Q','MS','application','system','- implements_to: '+name))
        p=app/'knowledge/application/APP-A/MS-Q/API-001/API-001.md';p.parent.mkdir(parents=True)
        href='https://github.com/test/provider/blob/main/docs/knowledge/application/SYS-A/APP-B/MS-Q/MS-Q.md'
        p.write_text(entity('API-001','API','application','application','- implements_to: [APP-A/MS-Q]('+href+')'))
        data=validate(app)
        self.assertTrue(any(x['rule']=='relations.link_identity' and x['status']=='FAIL' for x in data['checks']))

    def test_verified_flat_ms_is_read_compatible(self):
        from knowledge_validation.core import validate
        self.put(self.system,'APP-A','APP','application','system','- implements_to: SYS-A')
        path=self.put(self.system,'MS-Q','MS','application','system','- implements_to: APP-A')
        data=validate(self.system)
        self.assertFalse(any(x['status']=='FAIL' and x['rule']=='structure.layout' and x['object']==str(path) for x in data['checks']))

    def test_migration_includes_dependency_identity_registration(self):
        from knowledge_validation.migration import preview
        for name in ('APP-A','APP-B'):
            self.put(self.system,name,'APP','application','system','- implements_to: SYS-A')
        self.put(self.system,'MS-Q','MS','application','system','- implements_to: APP-A')
        (self.client/'knowledge-links.yaml').write_text('links:\n'+self.link('dependency','provider','system',['APP-A/MS-Q']))
        result=preview(self.world(),'APP-A/MS-Q','APP-B')
        self.assertTrue(any(x['path'].endswith('knowledge-links.yaml') and x['identity']=='APP-A/MS-Q' for x in result['references']))

    def test_identity_owner_cannot_bypass_explicit_offline_dependency(self):
        other=self.repo('other','system')
        self.put(other,'APP-A','APP','application','system','- implements_to: SYS-A')
        self.put(self.system,'MS-Q','MS','application','system','- implements_to: APP-A')
        (self.system/'knowledge-links.yaml').write_text('links:\n'+self.link('dependency','offline','system',['APP-A']))
        world=self.world(self.system,[other])
        row=next(r for r in world.records if r['id']=='MS-Q')
        self.assertEqual(row['identity_status'],'UNVERIFIED')
        self.assertEqual(row.get('id'),'MS-Q')

    def test_snapshot_change_downgrades_derived_payloads(self):
        from knowledge_validation.core import Report
        report=Report()
        path=self.system/'source.txt';path.write_text('before');report.snapshot.read(path)
        report.context={'identities':[{'status':'PASS'}],'consumption':[{'status':'PASS'}]}
        report.add('identity','PASS',path,'test','read')
        path.write_text('after')
        data=report.finish()
        self.assertEqual(data['context']['identities'][0]['status'],'UNVERIFIED')
        self.assertEqual(data['context']['consumption'][0]['status'],'UNVERIFIED')

    def test_migration_finds_descriptive_markdown_path_references(self):
        from knowledge_validation.migration import preview
        for name in ('APP-A','APP-B'):
            self.put(self.system,name,'APP','application','system','- implements_to: SYS-A')
        path=self.put(self.system,'MS-Q','MS','application','system','- implements_to: APP-A')
        note=self.system/'notes.md'
        note.write_text('[服务正文](/knowledge/application/MS-Q.md)')
        world=self.world(self.system)
        result=preview(world,'APP-A/MS-Q','APP-B')
        self.assertTrue(any(r['path']==str(note) and r.get('target_path')==str(path) for r in result['references']))

    def test_app_http_generation_refuses_duplicate_global_identity(self):
        from knowledge_validation import links as federation_links
        app=self.repo('application','application')
        (app/'knowledge-links.yaml').write_text('links:\n'+self.link('parent','provider'))
        self.put(self.system,'APP-A','APP','application','system','- implements_to: SYS-A')
        p=self.system/'knowledge/application/other/APP-A.md';p.parent.mkdir(parents=True)
        p.write_text(entity('APP-A','APP','application','system','- implements_to: SYS-B'))
        with self.assertRaises(ValueError):
            federation_links.cross_layer_href(app,'APP-A',path_parent='SYS-A')

if __name__=='__main__': unittest.main()
