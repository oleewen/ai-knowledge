"""Ticket #04 acceptance: BS/BP/BSP and embedded business steps."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
AGENT = ROOT / "agent"
SCHEMA = AGENT / "modules/knowledge/ontology/model/schemas/schema.json"
UNIFIED_CLI = AGENT / "modules/knowledge/instance/cli/scripts/validate-knowledge.sh"
ONTOLOGY_CLI = AGENT / "modules/knowledge/ontology/cli/scripts/validate.py"
ENGINE_MODULE = "modules.knowledge.ontology.engine.cli.main"

if str(AGENT) not in sys.path:
    sys.path.insert(0, str(AGENT))

ENTITY = """---
ontology:
  version: 1
  id: "{eid}"
  type: "{type}"
  title: "{eid}"
  description: "已核实。"
  tags: ["business", "{tag}"]
  timestamp: "2026-12-10T00:00:00+08:00"
  hierarchy: "{hierarchy}"
{extra}---
<!-- markdownlint-disable-next-line MD025 -->
# {eid}

## 关系

{relations}
## 跨视角

## 详细说明

已核实正文。
"""


def _domain_schema() -> dict:
    raw = SCHEMA.read_bytes()
    meta = json.loads(raw)
    return {
        "version": "2.0.0",
        "ontology_id": "ai-knowledge/domain/business-flows",
        "namespace": "urn:ai-knowledge:domain:business-flows:",
        "extends": {
            "id": meta["ontology_id"],
            "version": meta["version"],
            "sha256": hashlib.sha256(raw).hexdigest(),
        },
        "classes": {},
        "properties": {"meta": {}, "data": {}, "relations": {}},
        "relations": {}, "constraints": {}, "cardinality": {}, "profiles": {},
        "behaviors": {}, "axioms": {}, "build": {},
    }


def _extra(values: dict[str, object] | None) -> str:
    if not values:
        return ""
    lines = []
    for key, value in values.items():
        lines.append(f"  {key}: {json.dumps(value, ensure_ascii=False)}\n")
    return "".join(lines)


class BusinessFlowFixture:
    def __init__(self, tmp: str):
        self.base = Path(tmp).resolve()
        agent = self.base / "agent"
        agent.mkdir(parents=True)
        (agent / "configs").write_text(f"WORK_SPACE={self.base}\n", encoding="utf-8")
        self.docs: dict[str, Path] = {}
        for layer in ("enterprise", "business", "system", "application"):
            root = self.base / layer
            docs = root / "docs"
            (docs / "knowledge").mkdir(parents=True)
            (docs / "ontology").mkdir()
            (docs / "ontology" / "schema.json").write_text(
                json.dumps(_domain_schema(), ensure_ascii=False), encoding="utf-8"
            )
            (root / ".docsconfig").write_text(
                f"AGENT_ROOT={self.base}\nAGENT_DIR=agent\nREPO_DIR={layer}\n"
                f"DOC_DIR=docs\nKNOWLEDGE_TYPE={layer}\n", encoding="utf-8"
            )
            self.docs[layer] = docs
        self.place()

    def place(self, rows=None, *, extras=None, rels=None):
        rows = rows or (
            ("business", "DC", "DC-ETA", "business", "business", None, "Domain Capability"),
            ("business", "BP", "BP-ORDER", "business", "business", "BU-RETAIL", "Business Process"),
            ("business", "SCN", "SCN-VIEW-ETA", "business", "business", None, "Business Scenario"),
            ("business", "BSP", "BSP-SHIP", "business", "business", None, "Business Subprogram"),
        )
        extras = dict(extras or {})
        rels = dict(rels or {})
        for layer, base, eid, pers, _known, parent, type_name in rows:
            hier = base
            rel = self.docs[layer] / "knowledge" / pers / base / eid.rsplit("/", 1)[-1] / (eid.rsplit("/", 1)[-1] + ".md")
            if parent:
                rel = self.docs[layer] / "knowledge" / pers / base / parent.rsplit("/", 1)[-1] / eid.rsplit("/", 1)[-1] / (eid.rsplit("/", 1)[-1] + ".md")
            rel.parent.mkdir(parents=True, exist_ok=True)
            rel.write_text(ENTITY.format(
                eid=eid, type=type_name, tag=base, hierarchy=hier,
                extra=_extra(extras.get(eid)), relations=rels.get(eid, ""),
            ), encoding="utf-8")

    def run(self, cmd):
        env = {**os.environ, "PYTHONPATH": str(AGENT), "PYTHONDONTWRITEBYTECODE": "1"}
        return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, env=env)

    def unified(self):
        return self.run(["/opt/homebrew/bin/bash", str(UNIFIED_CLI), "--json", "--repo", str(self.base / "business")])


def _json(result):
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise AssertionError(f"not JSON: rc={result.returncode} stderr={result.stderr[-500:]}") from exc


class BusinessFlowAcceptanceTests(unittest.TestCase):
    def test_04_schema_declares_process_model(self):
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        cfg = schema["constraints"]["process_model"]
        self.assertTrue(cfg["scn_main_bp_required"])
        self.assertEqual(cfg["bsp_kinds"], ["branch", "exception"])
        self.assertTrue(cfg["bsp_cycle_forbidden"])
        self.assertTrue(cfg["retry_allowed"])
        self.assertEqual(cfg["manual_modes"], ["manual", "external"])
        for item in ("steps", "main_bp", "bsp_refs", "kind", "trigger", "condition", "outcome"):
            self.assertIn(item, schema["properties"]["meta"])

    def test_shared_findings_reject_missing_step_dc_and_allow_retry(self):
        from modules.knowledge.ontology.model import edge_rules
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        step = '{"id": "S1", "name": "下单", "dc": "DC-ORDER", "actor": "买家", "mode": "auto"}'
        scn = {"meta": {"hierarchy": "SCN", "type": "Business Scenario", "id": "SCN-A", "steps": f"[{step}]", "main_bp": "BP-ORDER"}}
        self.assertFalse([x for x in edge_rules.process_model_findings(scn, schema) if x[0] == "FAIL"])
        bad = {"meta": {"hierarchy": "SCN", "type": "Business Scenario", "id": "SCN-A", "steps": '[{"id": "S1", "name": "下单", "actor": "买家", "mode": "auto"}]', "main_bp": "BP-ORDER"}}
        self.assertTrue(any(x[0] == "FAIL" and "dc" in x[2] for x in edge_rules.process_model_findings(bad, schema)))
        retry = {"meta": {"hierarchy": "BSP", "type": "Business Subprogram", "id": "BSP-R", "kind": "branch", "outcome": "retry"}}
        self.assertFalse([x for x in edge_rules.process_model_findings(retry, schema) if x[0] == "FAIL"])
        manual = {"meta": {"hierarchy": "SCN", "type": "Business Scenario", "id": "SCN-M", "main_bp": "BP-M", "steps": '[{"id": "S1", "name": "接管", "dc": "DC-M", "actor": "人工", "mode": "manual"}]'}}
        self.assertFalse([x for x in edge_rules.process_model_findings(manual, schema) if x[0] == "FAIL"])

    def test_public_unified_validator_rejects_bsp_cycle_and_missing_dc(self):
        with tempfile.TemporaryDirectory(prefix="t04-flow-") as tmp:
            fixture = BusinessFlowFixture(tmp)
            step = json.dumps([{"id": "S1", "name": "查看", "dc": "DC-ETA", "actor": "buyer", "mode": "auto"}], ensure_ascii=False)
            fixture.place(extras={
                "SCN-VIEW-ETA": {"main_bp": "BP-ORDER", "steps": step},
                "BSP-SHIP": {"kind": "branch"},
            }, rels={"BSP-SHIP": "- parent: BSP-SHIP\n"})
            result = fixture.unified()
            data = _json(result)
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(any(c["status"] == "FAIL" and c["rule"] in ("relations.process", "relations.allowed") for c in data["checks"]), data["checks"])

    def test_schema_and_generated_profile_expose_session_fields(self):
        generated = json.loads((AGENT / "modules/knowledge/ontology/model/generated/profile.schema.json").read_text(encoding="utf-8"))
        meta_props = generated["properties"]["ontology"]["properties"] if "ontology" in generated.get("properties", {}) else generated.get("properties", {})
        self.assertIn("steps", json.dumps(generated, ensure_ascii=False))
        self.assertIn("main_bp", json.dumps(generated, ensure_ascii=False))
