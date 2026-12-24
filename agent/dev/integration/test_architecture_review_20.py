"""Ticket #20: evidence-aware review snapshots and bounded governance outcomes."""
import json, sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]; AGENT=ROOT/'agent'
if str(AGENT) not in sys.path: sys.path.insert(0,str(AGENT))
from modules.knowledge.ontology.model import edge_rules
SCHEMA=AGENT/'modules/knowledge/ontology/model/schemas/schema.json'
class ArchitectureReview20Tests(unittest.TestCase):
    def setUp(self): self.schema=json.loads(SCHEMA.read_text())
    def test_snapshot_requires_source_baseline_and_separates_planning_from_actual(self):
        out=edge_rules.review_findings({'meta':{'snapshot_id':'S1','source_baseline':'commit:abc','planning_assumption':'future','actual_behavior':None}},self.schema)
        self.assertTrue(any(x[0]=='PASS' and '来源基线' in x[2] for x in out),out)
        self.assertTrue(any(x[0]=='PASS' and '规划备选' in x[2] for x in out),out)
        missing=edge_rules.review_findings({'meta':{'snapshot_id':'S1'}},self.schema)
        self.assertTrue(any(x[0]=='UNVERIFIED' and '来源基线' in x[2] for x in missing),missing)
    def test_review_outcomes_are_tracked_and_exception_is_bounded(self):
        cfg=self.schema['constraints']['architecture_review']
        self.assertIn('限范围例外',cfg['review_outcomes'])
        self.assertTrue(cfg['exception_no_scope_escape'])
        out=edge_rules.review_findings({'meta':{'review_outcome':'限范围例外','exception_scope':'one system','downstream_deviation':'x'}},self.schema)
        self.assertTrue(any(x[0]=='PASS' and '限范围例外' in x[2] for x in out),out)
        bad=edge_rules.review_findings({'meta':{'exception_scope':'all'}},self.schema)
        self.assertTrue(any(x[0]=='FAIL' and '限定范围' in x[2] for x in bad),bad)
if __name__=='__main__': unittest.main()
