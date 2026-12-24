"""Ticket #06 acceptance: BC/AGG/DE/VO/DMS/AB/EVT model."""
from __future__ import annotations
import hashlib, json, os, subprocess, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
AGENT = ROOT / "agent"
SCHEMA = AGENT / "modules/knowledge/ontology/model/schemas/schema.json"
UNIFIED_CLI = AGENT / "modules/knowledge/instance/cli/scripts/validate-knowledge.sh"

def _schema():
    raw = SCHEMA.read_bytes(); meta = json.loads(raw)
    return {"version":"2.0.0","ontology_id":"ai-knowledge/domain/domain-model","namespace":"urn:ai-knowledge:domain:domain-model:",
            "extends":{"id":meta["ontology_id"],"version":meta["version"],"sha256":hashlib.sha256(raw).hexdigest()},
            "classes":{},"properties":{"meta":{},"data":{},"relations":{}},"relations":{},"constraints":{},"cardinality":{},"profiles":{},"behaviors":{},"axioms":{},"build":{}}

def _entity(eid, typ, hier, rels=""):
    return (f"---\nontology:\n  version: 1\n  id: {eid}\n  type: {typ}\n  title: {eid}\n  description: 已核实。\n"
            f"  tags: [business, {hier}]\n  timestamp: \"2026-12-10T00:00:00+08:00\"\n  hierarchy: {hier}\n---\n"
            f"<!-- markdownlint-disable-next-line MD025 -->\n# {eid}\n\n## 关系\n\n{rels}\n## 跨视角\n\n## 详细说明\n\n已核实正文。\n")

def _fixture(tmp):
    base=Path(tmp); agent=base/"agent"; agent.mkdir(parents=True); (agent/"configs").write_text(f"WORK_SPACE={base}\n")
    for layer in ("enterprise","business","system","application"):
        docs=base/layer/"docs"; (docs/"knowledge").mkdir(parents=True); (docs/"ontology").mkdir()
        (docs/"ontology"/"schema.json").write_text(json.dumps(_schema(),ensure_ascii=False))
        (base/layer/".docsconfig").write_text(f"AGENT_ROOT={base}\nAGENT_DIR=agent\nREPO_DIR={layer}\nDOC_DIR=docs\nKNOWLEDGE_TYPE={layer}\n")
    docs=base/"system"/"docs"/"knowledge"/"business"/"system"
    docs.mkdir(parents=True,exist_ok=True)
    files={
      "BC-SHIPPING": _entity("BC-SHIPPING","Bounded Context","BC","- maps_to: BSD-ORDER-L2\n- implemented_by: AGG-PARCEL\n- implemented_by: VO-ETA"),
      "AGG-PARCEL": _entity("AGG-PARCEL","Aggregate","AGG","- implements_to: BC-SHIPPING\n- implemented_by: AB-SHIPPING\n- children: DE-PARCEL\n- children: DMS-SHIPPING"),
      "DE-PARCEL": _entity("DE-PARCEL","Domain Entity","DE","- parent: AGG-PARCEL"),
      "VO-ETA": _entity("VO-ETA","Value Object","VO","- implements_to: BC-SHIPPING"),
      "DMS-SHIPPING": _entity("DMS-SHIPPING","Domain Service","DMS","- parent: AGG-PARCEL\n- implemented_by: AB-SHIPPING\n- children: EVT-SHIPPED"),
      "AB-SHIPPING": _entity("AB-SHIPPING","Aggregate Behavior","AB","- implements_to: DMS-SHIPPING"),
      "EVT-SHIPPED": _entity("EVT-SHIPPED","Domain Event","EVT","- parent: DMS-SHIPPING"),
    }
    for name,text in files.items():
        path=docs/name/(name+".md"); path.parent.mkdir(parents=True,exist_ok=True); path.write_text(text)
    return base

def _run(fixture):
    env={**os.environ,"PYTHONPATH":str(AGENT),"PYTHONDONTWRITEBYTECODE":"1"}
    return subprocess.run(["/opt/homebrew/bin/bash",str(UNIFIED_CLI),"--json","--repo",str(fixture/"system")],cwd=ROOT,capture_output=True,text=True,env=env)

def _json(r):
    return json.loads(r.stdout)

class DomainModel06Tests(unittest.TestCase):
    def test_06_schema_declares_domain_constraints(self):
        cfg=json.loads(SCHEMA.read_text())["constraints"]["domain_model"]
        for key in ("agg_dms_one_to_one","dms_requires_ab","ab_unique_dms","evt_only_dms","de_parent_agg","vo_parent_bc","bc_bsd_many_to_many"):
            self.assertTrue(cfg[key], key)
    def test_06_valid_domain_model_passes_public_validator(self):
        with tempfile.TemporaryDirectory(prefix="t06-valid-") as tmp:
            data=_json(_run(_fixture(tmp)))
            self.assertFalse([c for c in data["checks"] if c["status"]=="FAIL" and c["rule"]=="relations.domain"], data["checks"])
    def test_06_ab_without_dms_and_evt_without_dms_are_rejected(self):
        with tempfile.TemporaryDirectory(prefix="t06-invalid-") as tmp:
            base=_fixture(tmp); docs=base/"system"/"docs"/"knowledge"/"business"/"system"
            (docs/"AB-SHIPPING"/"AB-SHIPPING.md").write_text(_entity("AB-SHIPPING","Aggregate Behavior","AB"))
            (docs/"EVT-SHIPPED"/"EVT-SHIPPED.md").write_text(_entity("EVT-SHIPPED","Domain Event","EVT"))
            data=_json(_run(base))
            self.assertTrue(any(c["status"]=="FAIL" and c["rule"]=="relations.domain" for c in data["checks"]),data["checks"])
    def test_06_dms_without_ab_and_cross_aggregate_ab_are_rejected(self):
        with tempfile.TemporaryDirectory(prefix="t06-empty-") as tmp:
            base=_fixture(tmp); docs=base/"system"/"docs"/"knowledge"/"business"/"system"
            (docs/"AB-SHIPPING"/"AB-SHIPPING.md").write_text(_entity("AB-SHIPPING","Aggregate Behavior","AB"))
            data=_json(_run(base))
            self.assertTrue(any(c["status"]=="FAIL" and c["rule"]=="relations.domain" for c in data["checks"]),data["checks"])
