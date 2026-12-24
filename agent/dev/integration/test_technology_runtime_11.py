"""Ticket #11: technical selection, runtime evidence and platform binding."""
import json, sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]; AGENT=ROOT/'agent'
if str(AGENT) not in sys.path: sys.path.insert(0,str(AGENT))
from modules.knowledge.ontology.model import edge_rules
SCHEMA=AGENT/'modules/knowledge/ontology/model/schemas/schema.json'
class TechnologyRuntime11Tests(unittest.TestCase):
    def setUp(self): self.s=json.loads(SCHEMA.read_text())
    def test_selection_basis_quality_and_impl_consumer_separation(self):
        meta={'hierarchy':'SYS','type':'System','perspective':'technical','selection_basis':'reliability','quality_requirements':'NFR-001','implementation_systems':['SYS-A'],'consumer_systems':['SYS-B']}
        out=edge_rules.technology_findings(meta,'',self.s)
        self.assertTrue(any(x[0]=='PASS' and '选型依据' in x[2] for x in out),out)
        self.assertTrue(any(x[0]=='PASS' and '实现方' in x[2] for x in out),out)
    def test_external_platform_no_internal_system_and_out_of_catalog_rejected(self):
        out=edge_rules.technology_findings({'hierarchy':'TPL','type':'Technical Platform','perspective':'technical','external_platform':True},'',self.s)
        self.assertTrue(any(x[0]=='PASS' and '外部平台' in x[2] for x in out),out)
        bad=edge_rules.technology_findings({'hierarchy':'APP','type':'Application','perspective':'technical','selection_outside_platform':True},'',self.s)
        self.assertTrue(any(x[0]=='FAIL' and '平台目录' in x[2] for x in bad),bad)
    def test_runtime_evidence_missing_unverified_and_secret_fails(self):
        out=edge_rules.technology_findings({'hierarchy':'MW','type':'Middleware','perspective':'technical','evidence_status':'UNVERIFIED','credential_ref':'password=x'},'token=y',self.s)
        self.assertTrue(any(x[0]=='UNVERIFIED' and '运行机制' in x[2] for x in out),out)
        self.assertTrue(any(x[0]=='FAIL' and '凭据' in x[2] for x in out),out)
if __name__=='__main__': unittest.main()
