"""Ticket #17 acceptance: segment onboarding, library identity and DC/EC readiness."""
from __future__ import annotations
import json, sys, unittest
from pathlib import Path
REPO=Path(__file__).resolve().parents[3]; AGENT=REPO/'agent'
if str(AGENT) not in sys.path: sys.path.insert(0,str(AGENT))
from modules.knowledge.ontology.model import edge_rules
SCHEMA=AGENT/'modules/knowledge/ontology/model/schemas/schema.json'

class SegmentOnboarding17Tests(unittest.TestCase):
    def setUp(self): self.schema=json.loads(SCHEMA.read_text(encoding='utf-8'))
    def test_bs_can_bind_one_library_and_other_segments_do_not_block(self):
        meta={'hierarchy':'BS','type':'Business Solution','perspective':'business','id':'BS-LOG',
              'responsibility_org':'ORG-A','planning_status':'planned','library_binding':'LIB-BS-LOG',
              'service_scope':'国内退款','effective_standard':'退款规范',
              'ec_assignments':json.dumps([dict(ec='EC-SETTLE', role='主责',
                                                organization='ORG-A', scope='国内', service_users='买家',
                                                requirement='当日到账')])}
        findings=edge_rules.business_capability_findings({'meta':meta,'edges':[]},self.schema)
        self.assertTrue(any(x[0]=='PASS' and '建库绑定' in x[2] for x in findings),findings)
        self.assertTrue(any(x[0]=='PASS' and '其他方案未就绪' in x[2] for x in findings),findings)
    def test_unbound_assignment_rejects_duplicate_domain(self):
        row = dict(ec="EC-SETTLE", role="主责", organization="清算组", scope="国内",
                   service_users="买家", requirement="当日到账", domain="BD-ORDER")
        bs = dict(hierarchy="BS", id="BS-LOG", model_version="v2", responsibility_org="共享中心",
                  ec_assignments=json.dumps([row]))
        findings = edge_rules.business_capability_findings({"meta": bs, "edges": []}, self.schema)
        self.assertTrue(any(status == "FAIL" and "责任领域" in evidence
                            for status, _, evidence in findings), findings)

    def test_active_bs_without_library_is_unverified(self):
        meta={'hierarchy':'BS','type':'Business Solution','perspective':'business','id':'BS-LOG','responsibility_org':'ORG-A','segment_status':'active'}
        findings=edge_rules.business_capability_findings({'meta':meta,'edges':[]},self.schema)
        self.assertTrue(any(x[0]=='UNVERIFIED' and '建库绑定' in x[2] for x in findings),findings)
    def test_one_library_cannot_reference_multiple_bs(self):
        meta={'hierarchy':'BS','type':'Business Solution','perspective':'business','id':'BS-LOG','responsibility_org':'ORG-A','library_binding':'LIB-A'}
        findings=edge_rules.business_capability_findings({'meta':meta,'edges':[('maps_to','LIB-A'),('maps_to','LIB-B')]},self.schema)
        self.assertTrue(any(x[0]=='FAIL' and '一个业务库' in x[2] for x in findings),findings)
    def test_planning_without_l1_and_candidate_dc_and_l1_shared_domain(self):
        meta={'hierarchy':'DC','type':'Domain Capability','perspective':'business','id':'DC-CAND','candidate_owner':'BS-LOG'}
        findings=edge_rules.business_capability_findings({'meta':meta,'edges':[]},self.schema)
        self.assertTrue(any(x[0]=='UNVERIFIED' and '归属未明' in x[2] for x in findings),findings)
        l1={'hierarchy':'BSD-L1','type':'Business Subdomain','perspective':'business','id':'BSD-ORDER-L1','candidate_owner':'BS-LOG'}
        entity = {"meta": l1, "edges": [("parent", "BD-ORDER")]}
        findings = edge_rules.business_capability_findings(
            entity, self.schema, {"BSD-ORDER-L1": entity, "BD-ORDER": {"hierarchy": "BD"}})
        self.assertTrue(any(x[0]=='PASS' and '一级子域' in x[2] for x in findings),findings)

if __name__=='__main__': unittest.main()
