"""Tickets #14-#16: logistics replay, unified cutover and isolated install evidence."""
from __future__ import annotations
import json, sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]; AGENT=ROOT/'agent'
if str(AGENT) not in sys.path: sys.path.insert(0,str(AGENT))
from agent.dev.integration.test_logistics_replay import notify_once
from modules.sdx.shared import DERIVED_VIEWS, COVERAGE_STATES, handoff_summary

class FinalAcceptance14To16Tests(unittest.TestCase):
    def test_logistics_notification_one_shot_and_24h_boundary(self):
        t0='2026-12-20T10:00:00+08:00'
        self.assertEqual(notify_once([('PKG-A',1,t0),('PKG-A',2,'2026-12-21T10:00:00+08:00')])['PKG-A']['notifications'],1)
        self.assertEqual(notify_once([('PKG-A',1,t0),('PKG-A',2,'2026-12-21T09:59:59+08:00')])['PKG-A']['notifications'],0)
        self.assertEqual(notify_once([('PKG-A',1,t0),('PKG-A',2,'2026-12-22T10:00:00+08:00')])['PKG-A']['notifications'],1)
    def test_unified_cutover_has_one_40_entity_contract(self):
        schema=json.loads((AGENT/'modules/knowledge/ontology/model/schemas/schema.json').read_text())
        self.assertEqual(len(schema['classes']['types']),40)
        self.assertEqual(len(DERIVED_VIEWS),8)
        self.assertEqual(len(COVERAGE_STATES),5)
        self.assertIn('delivery_handoff', schema['constraints'])
        self.assertIn('coverage_views', schema['constraints'])
    def test_isolated_install_fixture_keeps_new_srs_fsd_skill_names(self):
        for name in ('sdx-srs','sdx-fsd','sdx-test'):
            self.assertTrue((AGENT/'skills'/name/'SKILL.md').is_file(),name)
        for old in ('sdx-feature','sdx-function-spec','sdx-business'):
            self.assertFalse((AGENT/'skills'/old).exists(),old)
    def test_delivery_summary_is_read_only_and_counts_two_mvps(self):
        rows=[{'id':'SRS-1'}, {'id':'PRD-1','parent':'SRS-1'}, {'id':'PRD-2','parent':'SRS-1'},
              {'id':'FSD-1','parent':'ASD-1','path':'MVP-1/fsds/FSD-1.md'}]
        out=handoff_summary(rows)
        self.assertTrue(out['read_only']); self.assertEqual(out['counts']['PRD'],2)

if __name__=='__main__': unittest.main()
