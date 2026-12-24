"""Ticket #13: two-MVP delivery handoff keeps FT mappings and authoritative sources read-only."""
from __future__ import annotations
import sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]; AGENT=ROOT/'agent'
if str(AGENT) not in sys.path: sys.path.insert(0,str(AGENT))
from modules.sdx.shared import handoff_summary, validate_delivery_constraints

class DeliveryHandoff13Tests(unittest.TestCase):
    def records(self):
        return [
          {'id':'ANALYSIS-001'},
          {'id':'SRS-001','parent':'ANALYSIS-001'},
          {'id':'PRD-001','parent':'SRS-001','mvp':'MVP-1'},
          {'id':'PRD-002','parent':'SRS-001','mvp':'MVP-2'},
          {'id':'ASD-001','parent':'PRD-001','mvp':'MVP-1'},
          {'id':'ASD-002','parent':'PRD-002','mvp':'MVP-2'},
          {'id':'FSD-001','parent':'ASD-001','path':'MVP-1/fsds/FSD-001.md'},
          {'id':'FSD-002','parent':'ASD-002','path':'MVP-2/fsds/FSD-002.md'},
          {'id':'TDS-001','parent':'PRD-001'},
        ]
    def test_two_mvps_have_distinct_parent_chains_and_fsds(self):
        self.assertEqual(validate_delivery_constraints(self.records()),[])
        summary=handoff_summary(self.records())
        self.assertTrue(summary['read_only'])
        self.assertEqual(summary['errors'],[])
        self.assertEqual(summary['counts']['FSD'],2)
        self.assertEqual(summary['counts']['PRD'],2)
    def test_missing_fsd_wrong_place_old_name_and_central_write_are_rejected(self):
        bad=self.records()+[
          {'id':'FSD-BAD','parent':'ASD-001','path':'MVP-1/FSD-BAD.md'},
          {'id':'FEATURE-OLD','parent':'SRS-001'},
          {'id':'PRD-003','parent':'SRS-001','central_spec_written':True},
        ]
        errors=validate_delivery_constraints(bad)
        self.assertTrue(any('fsds' in x for x in errors),errors)
        self.assertTrue(any('retired' in x for x in errors),errors)
        self.assertTrue(any('read-only' in x for x in errors),errors)
if __name__=='__main__': unittest.main()
