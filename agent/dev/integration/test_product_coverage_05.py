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

def fixture(tmp, *, bs_steps):
    base=Path(tmp); agent=base/"agent"; agent.mkdir(parents=True); (agent/"configs").write_text(f"WORK_SPACE={base}\n")
    for layer in ("enterprise","business","system","application"):
        docs=base/layer/"docs"; (docs/"knowledge").mkdir(parents=True); (docs/"ontology").mkdir(); (docs/"ontology"/"schema.json").write_text(json.dumps(schema(),ensure_ascii=False)); (base/layer/".docsconfig").write_text(f"AGENT_ROOT={base}\nAGENT_DIR=agent\nREPO_DIR={layer}\nDOC_DIR=docs\nKNOWLEDGE_TYPE={layer}\n")
    docs=base/"business"/"docs"/"knowledge"/"business"
    (docs / "SCN" / "SCN-A").mkdir(parents=True)
    # SCN steps JSON is a v2 string to satisfy constrained frontmatter.
    scn=docs/"SCN"/"SCN-A"/"SCN-A.md"; scn.write_text(entity("SCN-A","Business Scenario","SCN", "", '  steps: '+json.dumps(json.dumps(bs_steps,ensure_ascii=False))+'\n  main_bp: BP-A\n'))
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
        for key in ("candidate_pl","selected_pl"):
            self.assertIn(key,s["properties"]["meta"])
    def test_selected_line_must_stay_within_candidates(self):
        with tempfile.TemporaryDirectory(prefix="t05-product-") as tmp:
            base=fixture(tmp, bs_steps=[{"id":"S1","name":"查看","dc":"DC-A","actor":"buyer","mode":"auto","candidate_pl":["PL-A"],"selected_pl":["PL-B"]}])
            r,data=run(base)
            self.assertNotEqual(r.returncode,0)
            self.assertTrue(any(c["status"]=="FAIL" and c["rule"]=="relations.product" for c in data["checks"]),data["checks"])
    def test_ownership(self):
        from modules.knowledge.ontology.model.edge_rules import product_coverage_findings
        for kind, owner, wrong in [("PL", "BS", "PD"), ("PD", "PL", "BS"),
                                   ("PM", "PD", "PL"), ("FT", "PM", "PL"),
                                   ("FT", "PD", "FT"), ("UC", "FT", "PD"), ("SR", "PD", "FT")]:
            for parents, valid in [([], False), ([wrong], False), ([owner], True),
                                   ([owner, wrong], False)]:
                edges = [("parent", p + "-A") for p in parents]
                if kind == "PD":
                    edges.append(("mapped_by", "SYS-A"))
                row = dict(meta=dict(hierarchy=kind, model_version="v2"), edges=edges)
                findings = product_coverage_findings(row, json.loads(SCHEMA.read_text()))
                self.assertEqual(valid, not any(f[0] == "FAIL" for f in findings), row)

    def test_consumption_does_not_establish_system_ownership(self):
        from modules.knowledge.ontology.model.edge_rules import product_coverage_findings
        row = dict(meta=dict(hierarchy="PD", id="PD-A"),
                   edges=[("parent", "PL-A"), ("uses_to", "SYS-CONSUMER")])
        findings = product_coverage_findings(row, json.loads(SCHEMA.read_text()))
        self.assertTrue(any(f[0] == "FAIL" for f in findings))

    def test_manual_step_may_have_no_product(self):
        from modules.knowledge.ontology.model import edge_rules
        s=json.loads(SCHEMA.read_text())
        out=edge_rules.product_coverage_findings({"meta":{"hierarchy":"SCN","type":"Business Scenario","id":"SCN-A","steps":json.dumps([{"id":"S1","name":"接管","dc":"DC-A","actor":"人工","mode":"manual"}])},"edges":[]},s)
        self.assertFalse([x for x in out if x[0]=="FAIL"],out)
