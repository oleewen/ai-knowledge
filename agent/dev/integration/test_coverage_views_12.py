"""Ticket #12 acceptance: eight derived views and five coverage states."""
from __future__ import annotations
import sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]; AGENT=ROOT/"agent"
if str(AGENT) not in sys.path: sys.path.insert(0,str(AGENT))
from modules.sdx.shared import COVERAGE_STATES, DERIVED_VIEWS, coverage_state, derived_views, reverse_impact

EDGES={
 "maps_to":["EC-A→BU-A","DC-A→PD-A","BO-A→DD-A","BO-A→DS-A"],
 "implements_to":["DC-A→SC-A","SC-A→AC-A","FT-A→API-A","TC-A→MW-A"],
 "supports_to":["SC-A→AC-A"],
 "uses_to":["SCN-A→SYS-A","TC-A→MW-A"],
}

class CoverageViews12Tests(unittest.TestCase):
    def test_eight_views_are_derived_from_same_edges(self):
        views=derived_views(EDGES)
        self.assertEqual([v["view"] for v in views],list(DERIVED_VIEWS))
        self.assertTrue(all(v["links"] for v in views),views)
        self.assertTrue(all(v["state"]=="已承接" for v in views),views)
    def test_five_coverage_states_remain_distinct(self):
        self.assertEqual(coverage_state(required=True,linked=True,evidence="verified"),"已承接")
        self.assertEqual(coverage_state(required=True,linked=True,partial=True,evidence="verified"),"部分承接")
        self.assertEqual(coverage_state(required=True,linked=False,evidence="verified"),"未承接")
        self.assertEqual(coverage_state(required=False,evidence="verified"),"无需承接")
        self.assertEqual(coverage_state(required=True,linked=True,evidence="unverified"),"待核实")
        self.assertEqual(set(COVERAGE_STATES),{"已承接","部分承接","未承接","无需承接","待核实"})
    def test_reverse_impact_deduplicates_and_survives_cycles(self):
        impact=reverse_impact({"A":["B","B"],"B":["A"],"C":["A"]})
        self.assertEqual(impact["B"],["A"])
        self.assertEqual(impact["A"],["B","C"])
