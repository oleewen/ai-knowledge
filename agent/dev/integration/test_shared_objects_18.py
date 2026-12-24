"""Ticket #18: shared business objects, local extensions and external dependencies."""
from __future__ import annotations
import json, sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]; AGENT=ROOT/'agent'
if str(AGENT) not in sys.path: sys.path.insert(0,str(AGENT))
from modules.knowledge.ontology.model import edge_rules
SCHEMA=AGENT/'modules/knowledge/ontology/model/schemas/schema.json'

class SharedObjects18Tests(unittest.TestCase):
    def setUp(self): self.schema=json.loads(SCHEMA.read_text())
    def test_shared_bo_has_unique_main_definition_and_local_extension(self):
        ok={'meta':{'hierarchy':'BO','type':'Business Object','id':'BO-PARCEL','shared_bo':True,'main_definition_bs':'BS-PICKUP','local_extension_owner':'BS-DELIVERY','local_extension_fields':['delivery_state']}}
        out=edge_rules.shared_object_findings(ok,self.schema)
        self.assertTrue(any(x[0]=='PASS' and '主定义' in x[2] for x in out),out)
        self.assertTrue(any(x[0]=='PASS' and '局部扩展' in x[2] for x in out),out)
        bad={'meta':{'hierarchy':'BO','type':'Business Object','id':'BO-PARCEL','shared_bo':True,'overrides_public_identity':True}}
        out=edge_rules.shared_object_findings(bad,self.schema)
        self.assertTrue(any(x[0]=='FAIL' and '公共身份' in x[2] for x in out),out)
    def test_independent_lifecycle_needs_new_bo_and_external_dependency_distinguishes_unreadable(self):
        bad={'meta':{'hierarchy':'BO','type':'Business Object','id':'BO-TASK','independent_lifecycle':True,'reused_external_ref':'BO-PARCEL'}}
        self.assertTrue(any(x[0]=='FAIL' and '另建 BO' in x[2] for x in edge_rules.shared_object_findings(bad,self.schema)))
        ext=edge_rules.shared_object_findings({'meta':{'hierarchy':'BO','type':'Business Object','id':'BO-VEHICLE','external_domain_ref':'BS-SCHEDULE','source_readable':False,'qualification_check_ref':'DC-QUAL'}},self.schema)
        self.assertTrue(any(x[0]=='UNVERIFIED' and '外部库不可读' in x[2] for x in ext),ext)
        ok=edge_rules.shared_object_findings({'meta':{'hierarchy':'BO','type':'Business Object','id':'BO-VEHICLE','external_domain_ref':'BS-SCHEDULE','source_readable':True,'dependency_scope':'consumer-side','consumer_refs':['DC-QUAL']}},self.schema)
        self.assertTrue(any(x[0]=='PASS' and '跨库依赖' in x[2] for x in ok),ok)

if __name__=='__main__': unittest.main()
