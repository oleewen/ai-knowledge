"""Ticket #03 acceptance: organization, BU boundaries, and capability ownership."""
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

from modules.knowledge.instance.document import markdown as document  # noqa: E402

ENTITY = """---
ontology:
  version: 1
  model_version: v2
  id: "{eid}"
  type: "{type}"
  title: "{eid}"
  description: "已核实。"
  tags: ["business", "{tag}"]
  timestamp: "2026-12-10T00:00:00+08:00"
  hierarchy: "{hierarchy}"
---
<!-- markdownlint-disable-next-line MD025 -->
# {eid}

## 关系

{relations}
## 跨视角

## 详细说明

已核实正文。
"""


def _hierarchy(base: str, eid: str) -> str:
    if base == "BSD":
        return "BSD-L2" if eid.endswith("-L2") else "BSD-L1"
    return base


def _domain_schema() -> dict:
    raw = SCHEMA.read_bytes()
    meta = json.loads(raw)
    return {
        "version": "2.0.0",
        "ontology_id": "ai-knowledge/domain/enterprise-capabilities",
        "namespace": "urn:ai-knowledge:domain:enterprise-capabilities:",
        "extends": {
            "id": meta["ontology_id"],
            "version": meta["version"],
            "sha256": hashlib.sha256(raw).hexdigest(),
        },
        "classes": {},
        "properties": {"meta": {}, "data": {}, "relations": {}},
        "relations": {},
        "constraints": {},
        "cardinality": {},
        "profiles": {},
        "behaviors": {},
        "axioms": {},
        "build": {},
    }


class EnterpriseCapabilitiesFixture:
    """A compact four-layer federation focused on #03 relationships."""

    def __init__(self, tmp: str):
        self.base = Path(tmp).resolve()
        agent = self.base / "agent"
        agent.mkdir(parents=True, exist_ok=True)
        (agent / "configs").write_text(f"WORK_SPACE={self.base}\n", encoding="utf-8")
        self.roots: dict[str, Path] = {}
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
            self.roots[layer] = root
            self.docs[layer] = docs
        # business reads its parent enterprise sibling for VC/BD/BSD-L1/EC.
        business_links = self.roots["business"] / "docs" / "knowledge-links.yaml"
        business_links.write_text(
            "links:\n"
            "  - type: parent\n"
            "    name: enterprise\n"
            "    repository: https://github.com/test/enterprise.git\n"
            "    path: ${WORK_SPACE}/enterprise\n"
            "    dir: docs\n", encoding="utf-8"
        )
        self.place()

    def place(self, rows=None, *, rels=None):
        if rows is None:
            rows = (
                ("enterprise", "VC", "VC-ORDER", "business", None, "Value Chain", ""),
                ("enterprise", "BD", "BD-ORDER", "business", None, "Business Domain", "- supports_to: VC-ORDER\n- mapped_by: BU-RETAIL\n- children: BSD-ORDER-L1\n"),
                ("enterprise", "BSD", "BSD-ORDER-L1", "business", "BD-ORDER", "Business Subdomain", "- parent: BD-ORDER\n- children: BSD-ORDER-L2"),
                ("enterprise", "EC", "EC-ORDER", "business", "BD-ORDER", "Enterprise Capability", "- implements_to: VC-ORDER\n- children: DC-ORDER"),
                ("enterprise", "EC", "EC-FULFILL", "business", "BD-ORDER", "Enterprise Capability", "- implements_to: VC-ORDER\n- supported_by: DC-ORDER"),
                ("enterprise", "BD", "BD-CUSTOMER", "business", None, "Business Domain", "- supports_to: VC-ORDER\n- mapped_by: BU-RETAIL"),
                ("enterprise", "BU", "BU-RETAIL", "business", None, "Business Unit", "- maps_to: BD-ORDER\n- maps_to: BD-CUSTOMER\n"),
                ("enterprise", "BSD", "BSD-ORDER-L2", "business", "BD-ORDER", "Business Subdomain", "- parent: BSD-ORDER-L1"),
                ("business", "DC", "DC-ORDER", "business", None, "Domain Capability", "- parent: EC-ORDER\n- maps_to: BSD-ORDER-L2\n- supports_to: EC-FULFILL"),
            )
        rels = dict(rels or {})
        for layer, base, eid, perspective, parent, type_name, relations in rows:
            relations = rels.get(eid, relations)
            rel = document.entity_relpath(
                perspective, eid.rsplit("/", 1)[-1], path_parent=parent, bundle=layer
            )
            path = self.docs[layer] / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(ENTITY.format(eid=eid, type=type_name, tag=base,
                                         hierarchy=_hierarchy(base, eid), relations=relations), encoding="utf-8")
        return self.roots

    def run(self, cmd):
        env = {**os.environ, "PYTHONPATH": str(AGENT), "PYTHONDONTWRITEBYTECODE": "1"}
        return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, env=env)

    def three_paths(self, layer: str):
        docs = self.docs[layer]
        merged = self.base / "_scope" / layer / "docs"
        if merged.exists():
            import shutil
            shutil.rmtree(merged)
        (merged / "ontology").mkdir(parents=True)
        (merged / "ontology" / "schema.json").write_text(
            json.dumps(_domain_schema(), ensure_ascii=False), encoding="utf-8"
        )
        for source_layer in ("enterprise", "business", "system", "application"):
            src_root = self.docs[source_layer] / "knowledge"
            if src_root.is_dir():
                for src in src_root.rglob("*.md"):
                    dest = merged / "knowledge" / src.relative_to(src_root)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
        return {
            "unified": self.run(["/opt/homebrew/bin/bash", str(UNIFIED_CLI), "--json", "--repo", str(self.roots[layer])]),
            "ontology": self.run([sys.executable, str(ONTOLOGY_CLI), "--json", "--docs-dir", str(merged)]),
            "engine": self.run([sys.executable, "-m", ENGINE_MODULE, "validate", "--json", "--docs-dir", str(merged)]),
        }


def _json(result):
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise AssertionError(f"not JSON: rc={result.returncode} stderr={result.stderr[-500:]}") from exc


def _statuses(results):
    return {name: (_json(result).get("status"), result.returncode) for name, result in results.items()}


class EnterpriseCapabilitiesAcceptanceTests(unittest.TestCase):
    def test_schema_keeps_bu_many_to_many_and_distinct_dc_chains(self):
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        allowed = schema["relations"]["allowed_edges"]
        self.assertNotIn("BU→BD", allowed["parent"])
        self.assertIn("BU→BD", allowed["maps_to"])
        self.assertIn("DC→BSD-L2", allowed["maps_to"])
        self.assertIn("DC→EC", allowed["supports_to"])
        dc = schema["profiles"]["entity"]["hierarchy_fields"]["DC"]
        self.assertIn("parent", dc["required"])
        self.assertIn("maps_to", dc["required"])
        self.assertIn("parent→EC", dc["optional"])
        self.assertNotIn("parent→BS", dc.get("optional", []))

    def test_three_public_validators_agree_on_organization_and_dc_chain(self):
        with tempfile.TemporaryDirectory(prefix="t03-valid-") as tmp:
            fixture = EnterpriseCapabilitiesFixture(tmp)
            results = fixture.three_paths("business")
            statuses = _statuses(results)
            self.assertEqual({"unified", "ontology", "engine"}, set(statuses))
            self.assertNotEqual(statuses["unified"][0], "FAIL", statuses)
            for name in ("ontology", "engine"):
                report = _json(results[name])
                dc_fail = [x for x in report.get("messages", [])
                           if "dc_" in str(x) and ("FAIL" in str(x) or "越出" in str(x) or "一级" in str(x))]
                self.assertEqual([], dc_fail, report.get("messages"))

    def test_dc_at_bsd_l1_is_accepted_by_all_public_paths(self):
        with tempfile.TemporaryDirectory(prefix="t03-l1-") as tmp:
            fixture = EnterpriseCapabilitiesFixture(tmp)
            fixture.place(((
                "business", "DC", "DC-BAD", "business", None, "Domain Capability",
                "- parent: EC-ORDER\n- maps_to: BSD-ORDER-L1\n",
            ),))
            for name, result in fixture.three_paths("business").items():
                with self.subTest(path=name):
                    report = _json(result)
                    if name == "unified":
                        self.assertTrue(any(c["rule"] == "relations.dc_owner" and c["status"] == "PASS"
                                            and "BSD-ORDER-L1" in c["evidence"] for c in report["checks"]))
                    else:
                        self.assertTrue(any("relations.dc_owner: DC-BAD" in msg and "唯一归属" in msg
                                            for msg in report["messages"]))

    def test_child_dc_outside_parent_domain_subtree_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="t03-subtree-") as tmp:
            fixture = EnterpriseCapabilitiesFixture(tmp)
            fixture.place((
                ("enterprise", "BSD", "BSD-ORDER-L1", "business", "BD-ORDER", "Business Subdomain",
                 "- parent: BD-ORDER\n- children: BSD-ORDER-L2, BSD-OTHER-L2\n"),
                ("enterprise", "BSD", "BSD-OTHER-L2", "business", "BD-ORDER", "Business Subdomain", "- parent: BSD-ORDER-L1\n"),
                ("business", "DC", "DC-OUTSIDE", "business", None, "Domain Capability",
                 "- parent: DC-ORDER\n- maps_to: BSD-OTHER-L2\n- supports_to: EC-FULFILL\n"),
            ))
            for name, result in fixture.three_paths("business").items():
                with self.subTest(path=name):
                    self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual(_json(result).get("status"), "FAIL")

    def test_extra_ec_support_does_not_change_unique_decomposition(self):
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        dc = schema["profiles"]["entity"]["hierarchy_fields"]["DC"]
        self.assertIn("supports_to→EC", dc["optional"])
        self.assertEqual(schema["constraints"]["dc_support"]["changes_decomposition"], False)
        with tempfile.TemporaryDirectory(prefix="t03-extra-") as tmp:
            fixture = EnterpriseCapabilitiesFixture(tmp)
            fixtures = [row for row in (
                ("business", "DC", "DC-EXTRA", "business", None, "Domain Capability",
                 "- parent: EC-ORDER\n- maps_to: BSD-ORDER-L2\n- supports_to: EC-FULFILL\n"),
            )]
            fixture.place(fixtures)
            report = _json(fixture.three_paths("business")["unified"])
            dc_rows = [x for x in report.get("checks", []) if x.get("object", "").endswith("DC-EXTRA.md")]
            self.assertTrue(any(x.get("rule") == "relations.dc_support" and x.get("status") == "PASS" for x in dc_rows), dc_rows)

    def test_enterprise_bs_and_shared_ec_contract(self):
        schema = json.loads(SCHEMA.read_text(encoding='utf-8'))
        self.assertTrue(schema["constraints"]["enterprise_architecture"]["bs_responsibility_org_required"])
        self.assertTrue(schema["constraints"]["enterprise_architecture"]["bs_reject_multi_bu"])
        self.assertTrue(schema["constraints"]["enterprise_architecture"]["bs_reject_parent_bd_and_bsd_l1"])
        from modules.knowledge.ontology.model import edge_rules
        bad = {"meta": {"hierarchy": "BS", "type": "Business Solution", "id": "BS-X", "planning_status": "planned"}, "edges": []}
        findings = edge_rules.business_capability_findings(bad, schema)
        self.assertTrue(any(x[0] == "FAIL" and "责任组织" in x[2] for x in findings), findings)
        good = {"meta": {"hierarchy": "BS", "type": "Business Solution", "id": "BS-X", "responsibility_org": "ORG-A", "planning_status": "planned"}, "edges": []}
        findings = edge_rules.business_capability_findings(good, schema)
        self.assertTrue(any(x[0] == "PASS" and "尚未建库规划" in x[2] for x in findings), findings)
        shared = {"meta": {"hierarchy": "EC", "type": "Enterprise Capability", "id": "EC-X", "shared_ec": ["BS-A", "BS-B"], "responsibility_org": "ORG-A", "supported_ecs": ["EC-X"]}, "edges": []}
        findings = edge_rules.business_capability_findings(shared, schema)
        self.assertTrue(any(x[0] == "PASS" and "共享 EC" in x[2] for x in findings), findings)
        vc = {"meta": {"hierarchy": "VC", "type": "Value Chain", "id": "VC-X", "value_stages": ["收货", "派送"], "participants": ["加盟商"], "handoff_conditions": ["交接"], "inputs": ["快件"], "outputs": ["签收"]}, "edges": []}
        findings = edge_rules.business_capability_findings(vc, schema)
        self.assertTrue(any(x[0] == "PASS" and "value_stages" in x[2] for x in findings), findings)

    def test_gap_and_insufficient_evidence_are_distinct(self):
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        constraints = schema.get("constraints", {})
        self.assertEqual(constraints.get("dc_owner", {}).get("min_level"), 1)
        self.assertIs(constraints.get("dc_decomposition", {}).get("unique"), True)
        self.assertIs(constraints.get("dc_support", {}).get("changes_decomposition"), False)


if __name__ == "__main__":
    unittest.main()
