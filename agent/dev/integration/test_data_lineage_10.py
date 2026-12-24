"""Ticket #10 acceptance: BO/DD/DS/ENT and physical structure lineage."""
from __future__ import annotations
import json, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
AGENT=ROOT/"agent"
SCHEMA=AGENT/"modules/knowledge/ontology/model/schemas/schema.json"
import sys
if str(AGENT) not in sys.path: sys.path.insert(0,str(AGENT))
from modules.knowledge.ontology.model import edge_rules

class DataLineage10Tests(unittest.TestCase):
    def setUp(self): self.schema=json.loads(SCHEMA.read_text())
    def test_schema_declares_data_lineage_constraints(self):
        cfg=self.schema["constraints"]["data_lineage"]
        for key in ("bo_unique_dd","dd_ds_many_to_many","business_structure_requires_ent","technical_temporary_exemption","external_storage_mw_required","cache_projection_pds"):
            self.assertTrue(cfg[key], key)
    def test_bo_must_have_unique_dd_and_shared_ds_does_not_infer_ent(self):
        bo=edge_rules.data_lineage_findings({"meta":{"hierarchy":"BO-L2","type":"Business Object","id":"BO-A"},"edges":[("maps_to","DD-A"),("maps_to","DD-B")]},self.schema)
        self.assertTrue(any(x[0]=="FAIL" for x in bo))
        ds=edge_rules.data_lineage_findings({"meta":{"hierarchy":"DS","type":"Data Store","id":"DS-SHARED"},"edges":[]},self.schema)
        self.assertTrue(any(x[0]=="PASS" and "不推导" in x[2] for x in ds))
    def test_technical_exemption_cache_pds_and_external_mw_are_reported(self):
        tmp=edge_rules.data_lineage_findings({"meta":{"hierarchy":"TBL","type":"Data Table","id":"TBL-TMP","exemption_reason":"临时迁移表"},"edges":[]},self.schema)
        self.assertTrue(any(x[0]=="PASS" and "豁免" in x[2] for x in tmp))
        cache=edge_rules.data_lineage_findings({"meta":{"hierarchy":"ENT","type":"Entity","id":"ENT-C","projection_kind":"cache"},"edges":[]},self.schema)
        self.assertTrue(any(x[0]=="FAIL" and "PDS" in x[2] for x in cache))
        ext=edge_rules.data_lineage_findings({"meta":{"hierarchy":"ENT","type":"Entity","id":"ENT-E","external_storage":"S3"},"edges":[]},self.schema)
        self.assertTrue(any(x[0]=="UNVERIFIED" and "MW" in x[2] for x in ext))
    def test_business_structure_without_ent_is_unverified(self):
        out=edge_rules.data_lineage_findings({"meta":{"hierarchy":"ENT","type":"Entity","id":"ENT-X","data_owner":"DD-X"},"edges":[]},self.schema)
        self.assertTrue(any(x[0]=="UNVERIFIED" and "ENT" in x[2] for x in out))
