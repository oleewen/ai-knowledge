"""Ticket #05 acceptance: product candidate/actual coverage and PD/SYS ownership."""
from __future__ import annotations
import hashlib, json, os, subprocess, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
AGENT = ROOT / "agent"
SCHEMA = AGENT / "modules/knowledge/ontology/model/schemas/schema.json"
UNIFIED = AGENT / "modules/knowledge/instance/cli/scripts/validate-knowledge.sh"

def schema():
    raw=SCHEMA.read_bytes(); meta=json.loads(raw)
    return {"version":"2.0.0","ontology_id":"ai-knowledge/domain/product-coverage","namespace":"urn:ai-knowledge:domain:product-coverage:","extends":{"id":meta["ontology_id"],"version":meta["version"],"sha256":hashlib.sha256(raw).hexdigest()},"classes":{},"properties":{"meta":{},"data":{},"relations":{}},"relations":{},"constraints":{},"cardinality":{},"profiles":{},"behaviors":{},"axioms":{},"build":{}}

def entity(eid,typ,hier,rels="",extra=""):
    return f"---\nontology:\n  version: 1\n  model_version: v2\n  id: {eid}\n  type: {typ}\n  title: {eid}\n  description: 已核实。\n  tags: [product, {hier}]\n  timestamp: \"2026-12-10T00:00:00+08:00\"\n  hierarchy: {hier}\n{extra}---\n<!-- markdownlint-disable-next-line MD025 -->\n# {eid}\n\n## 关系\n\n{rels}\n## 跨视角\n\n## 详细说明\n\n已核实正文。\n"

def fixture(tmp, *, bs_steps, pd_rels="- parent: BS-A\n", sys_rels="", extra=None):
    base=Path(tmp); agent=base/"agent"; agent.mkdir(parents=True); (agent/"configs").write_text(f"WORK_SPACE={base}\n")
    for layer in ("enterprise","business","system","application"):
        docs=base/layer/"docs"; (docs/"knowledge").mkdir(parents=True); (docs/"ontology").mkdir(); (docs/"ontology"/"schema.json").write_text(json.dumps(schema(),ensure_ascii=False)); (base/layer/".docsconfig").write_text(f"AGENT_ROOT={base}\nAGENT_DIR=agent\nREPO_DIR={layer}\nDOC_DIR=docs\nKNOWLEDGE_TYPE={layer}\n")
    docs=base/"business"/"docs"/"knowledge"/"business"
    files={
      "BU-A": ("Business Unit","BU",""),
      "BS-A": ("Business Solution","BS",""),
      "SCN-A": ("Business Scenario","SCN",""),
      "PD-A": ("Product","PD",pd_rels),
      "PD-B": ("Product","PD","- parent: BS-A\n"),
    }
    for eid,(typ,hier,rels) in files.items():
        p=docs/hier/eid/(eid+".md"); p.parent.mkdir(parents=True,exist_ok=True); p.write_text(entity(eid,typ,hier,rels, (extra or {}).get(eid,"")))
    # SCN steps JSON is a v2 string to satisfy constrained frontmatter.
    scn=docs/"SCN"/"SCN-A"/"SCN-A.md"; scn.write_text(entity("SCN-A","Business Scenario","SCN", "", '  steps: '+json.dumps(json.dumps(bs_steps,ensure_ascii=False))+'\n  main_bp: BP-A\n'))
    docs2=base/"system"/"docs"/"knowledge"/"application"/"system"
    docs2.mkdir(parents=True,exist_ok=True)
    for eid,typ,hier,rels in [("SYS-A","System","SYS",sys_rels),("SYS-B","System","SYS","")]:
        p=docs2/hier/eid/(eid+".md"); p.parent.mkdir(parents=True,exist_ok=True); p.write_text(entity(eid,typ,hier,rels))
    return base

def run(base):
    env={**os.environ,"PYTHONPATH":str(AGENT),"PYTHONDONTWRITEBYTECODE":"1"}
    r=subprocess.run(["/opt/homebrew/bin/bash",str(UNIFIED),"--json","--repo",str(base/"business")],cwd=ROOT,capture_output=True,text=True,env=env)
    return r,json.loads(r.stdout)

class ProductCoverage05Tests(unittest.TestCase):
    def test_schema_and_constraints_declare_product_coverage(self):
        s=json.loads(SCHEMA.read_text())
        self.assertTrue(s["constraints"]["product_coverage"]["step_product_subset"])
        self.assertTrue(s["constraints"]["product_coverage"]["pd_sys_one_to_one"])
        for key in ("candidate_pd","selected_pd","actual_products"):
            self.assertIn(key,s["properties"]["meta"])
    def test_cross_bu_actual_product_must_stay_within_candidates(self):
        with tempfile.TemporaryDirectory(prefix="t05-product-") as tmp:
            base=fixture(tmp, bs_steps=[{"id":"S1","name":"查看","dc":"DC-A","actor":"buyer","mode":"auto","candidate_pd":["PD-A"],"selected_pd":["PD-B"]}])
            r,data=run(base)
            self.assertNotEqual(r.returncode,0)
            self.assertTrue(any(c["status"]=="FAIL" and c["rule"]=="relations.product" for c in data["checks"]),data["checks"])
    def test_pd_without_system_is_allowed_and_two_systems_are_rejected(self):
        from modules.knowledge.ontology.model import edge_rules
        s=json.loads(SCHEMA.read_text())
        ok=edge_rules.product_coverage_findings({"meta":{"hierarchy":"PD","type":"Product","id":"PD-A"},"edges":[("parent","BS-A")]},s)
        self.assertFalse([x for x in ok if x[0]=="FAIL"],ok)
        bad=edge_rules.product_coverage_findings({"meta":{"hierarchy":"PD","type":"Product","id":"PD-A"},"edges":[("parent","BS-A"),("uses_to","SYS-A"),("uses_to","SYS-B")]},s)
        self.assertTrue(any(x[0]=="FAIL" and "SYS" in x[2] for x in bad))
    def test_manual_step_may_have_no_product(self):
        from modules.knowledge.ontology.model import edge_rules
        s=json.loads(SCHEMA.read_text())
        out=edge_rules.product_coverage_findings({"meta":{"hierarchy":"SCN","type":"Business Scenario","id":"SCN-A","steps":json.dumps([{"id":"S1","name":"接管","dc":"DC-A","actor":"人工","mode":"manual"}])},"edges":[]},s)
        self.assertFalse([x for x in out if x[0]=="FAIL"],out)
