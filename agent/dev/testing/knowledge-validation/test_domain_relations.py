"""领域 schema 的类型与关系进入统一校验：领域类按 type 匹配领域关系边。"""
from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import yaml

from validation_fixture import ROOT, ValidationCase, BASH, CLI
import os
import subprocess
import sys


class DomainRelationValidationTests(ValidationCase):
    def setUp(self):
        super().setUp()
        self.config("enterprise")

    def _domain_schema(self) -> dict:
        meta_path = ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        sha = hashlib.sha256(meta_path.read_bytes()).hexdigest()
        return {
            "version": "2.0.0",
            "ontology_id": "ai-knowledge/domain/test-repo",
            "namespace": "urn:ai-knowledge:domain:test-repo:",
            "extends": {"id": meta["ontology_id"], "version": meta["version"], "sha256": sha},
            "classes": {
                "ChargeBill": {"hierarchy": "VC", "subClassOf": "meta:VC", "label": "收费单"},
                "Settlement": {"hierarchy": "VC", "subClassOf": "meta:VC", "label": "结算单"},
            },
            "properties": {"meta": {}, "data": {}, "relations": {
                "settles_to": {"verb": "settles_to", "reverse": "settled_by", "label": "结算至",
                               "description": "收费单结算到结算单",
                               "domain": "ChargeBill", "range": "Settlement"},
            }},
            "relations": {}, "constraints": {}, "cardinality": {}, "profiles": {},
            "behaviors": {}, "axioms": {}, "build": {},
        }

    def _write_entity(self, entity_id: str, type_id: str, relations: str = "") -> Path:
        # frontmatter 只接受内联列表与单层嵌套映射
        text = (
            "---\n"
            "ontology:\n"
            "  version: 1\n"
            f'  id: "{entity_id}"\n'
            f'  type: "{type_id}"\n'
            f'  title: "{entity_id}"\n'
            '  description: "已核实。"\n'
            '  tags: ["business", "VC"]\n'
            '  timestamp: "2026-12-10T00:00:00+08:00"\n'
            "  hierarchy: VC\n"
            "---\n"
            "<!-- markdownlint-disable-next-line MD025 -->\n"
            f"# {entity_id}\n\n"
            "## 关系\n\n" + relations + "\n"
            "## 跨视角\n\n"
            "## 详细说明\n\nTest.\n"
        )
        return self.put("knowledge/business/" + entity_id + ".md", text)

    def _run(self, *args):
        return self.run_cli(*args)

    def test_domain_type_entity_passes_structure(self):
        self.put("ontology/schema.json", json.dumps(self._domain_schema(), ensure_ascii=False))
        self._write_entity("VC-CB", "ChargeBill")
        data = self._run()
        fails = [c for c in data["checks"] if c["domain"] == "structure" and c["status"] == "FAIL"]
        self.assertEqual(fails, [], fails)

    def test_domain_relation_settles_to_allowed(self):
        self.put("ontology/schema.json", json.dumps(self._domain_schema(), ensure_ascii=False))
        self._write_entity("VC-CB", "ChargeBill", "- settles_to: VC-ST\n")
        self._write_entity("VC-ST", "Settlement", "- settled_by: VC-CB\n")
        data = self._run()
        failures = [c for c in data["checks"] if c["status"] == "FAIL"]
        self.assertEqual(failures, [], failures)
        self.assertTrue(any("settles_to" in str(c["evidence"]) for c in data["checks"]))

    def test_domain_relation_missing_reverse_fails(self):
        self.put("ontology/schema.json", json.dumps(self._domain_schema(), ensure_ascii=False))
        self._write_entity("VC-CB", "ChargeBill", "- settles_to: VC-ST\n")
        self._write_entity("VC-ST", "Settlement", "")
        data = self._run()
        reverse_fails = [c for c in data["checks"]
                         if c["domain"] == "relations" and c["rule"] == "relations.reverse"
                         and c["status"] == "FAIL"]
        self.assertEqual(len(reverse_fails), 1, data["checks"])
        self.assertIn("VC-ST.settled_by", reverse_fails[0]["evidence"])

    def test_domain_relation_rejects_wrong_endpoint(self):
        self.put("ontology/schema.json", json.dumps(self._domain_schema(), ensure_ascii=False))
        self._write_entity("VC-CB", "ChargeBill", "- settles_to: VC-CB2\n")
        self._write_entity("VC-CB2", "ChargeBill", "- settled_by: VC-CB\n")
        data = self._run()
        self.assertTrue(any(c["status"] == "FAIL" and c["rule"].startswith("relations.allowed")
                            for c in data["checks"]), data["checks"])


class DomainEntityMetaRelationTests(ValidationCase):
    """领域实体仍按元层级匹配通用关系（kind() 不得被领域类 id 覆盖）。"""

    def test_kind_of_domain_entity_stays_meta_hierarchy(self):
        sys.path.insert(0, str(ROOT / "agent/dev/tooling/tools"))
        from knowledge_validation import relations

        self.assertEqual(relations.kind("ENT-CB"), "ENT")
        self.assertEqual(relations.kind("APP-A/MS-A"), "MS")

    def test_allowed_edge_matches_meta_kind_or_domain_class(self):
        sys.path.insert(0, str(ROOT / "agent/dev/tooling/tools"))
        from knowledge_validation import relations

        allowed = {"implements_to": {("ENT", "DS")}, "settles_to": {("ChargeBill", "Settlement")}}
        self.assertTrue(relations._allowed_edge(allowed, "implements_to", "ENT", "DS", "ChargeBill", None))
        self.assertTrue(relations._allowed_edge(allowed, "settles_to", "ENT", "ENT", "ChargeBill", "Settlement"))
        self.assertFalse(relations._allowed_edge(allowed, "settles_to", "ENT", "ENT", None, None))

    def test_domain_entity_uses_generic_implements_to(self):
        self.config("system")
        meta_path = ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        sha = hashlib.sha256(meta_path.read_bytes()).hexdigest()
        document = {
            "version": "2.0.0", "ontology_id": "ai-knowledge/domain/test-repo",
            "namespace": "urn:ai-knowledge:domain:test-repo:",
            "extends": {"id": meta["ontology_id"], "version": meta["version"], "sha256": sha},
            "classes": {
                "ChargeBill": {"hierarchy": "ENT", "subClassOf": "meta:ENT", "label": "收费单"},
            },
            "properties": {"meta": {}, "data": {}, "relations": {}},
            "relations": {}, "constraints": {}, "cardinality": {}, "profiles": {},
            "behaviors": {}, "axioms": {}, "build": {},
        }
        self.put("ontology/schema.json", json.dumps(document, ensure_ascii=False))

        def write(entity_id: str, type_id: str, hierarchy: str, relations: str = "") -> None:
            self.put(
                f"knowledge/data/{entity_id}.md",
                "---\nontology:\n  version: 1\n"
                f'  id: "{entity_id}"\n  type: "{type_id}"\n  title: "{entity_id}"\n'
                '  description: "已核实。"\n'
                f'  tags: ["data", "{hierarchy}"]\n'
                '  timestamp: "2026-12-10T00:00:00+08:00"\n'
                f"  hierarchy: {hierarchy}\n"
                "---\n<!-- markdownlint-disable-next-line MD025 -->\n"
                f"# {entity_id}\n\n## 关系\n\n{relations}\n"
                "## 跨视角\n\n## 详细说明\n\n内容\n",
            )

        write("ENT-CB", "ChargeBill", "ENT", "- implements_to: DS-1\n")
        write("DD-1", "Data Domain", "DD", "")
        write("DS-1", "Data Store", "DS",
              "- implements_to: DD-1\n- implemented_by: ENT-CB\n")
        data = self.run_cli()
        messages = [f"{c['status']} {c['rule']}: {c['evidence']}" for c in data["checks"]]
        relation_fails = [m for m in messages if m.startswith("FAIL relations.")]
        self.assertEqual(relation_fails, [], relation_fails)
        self.assertIn("PASS relations.allowed: implements_to → DS-1", messages)


class DomainRelationValidateSkillPathTests(unittest.TestCase):
    """kn-ontology 的 validate.py 入口：单库 --docs-dir 同样识别领域类与领域关系。"""

    def test_docs_dir_validates_domain_types_and_relations(self):
        import hashlib
        import subprocess
        import sys

        meta_path = ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        sha = hashlib.sha256(meta_path.read_bytes()).hexdigest()
        document = {
            "version": "2.0.0", "ontology_id": "ai-knowledge/domain/test-repo",
            "namespace": "urn:ai-knowledge:domain:test-repo:",
            "extends": {"id": meta["ontology_id"], "version": meta["version"], "sha256": sha},
            "classes": {
                "ChargeBill": {"hierarchy": "VC", "subClassOf": "meta:VC", "label": "收费单"},
                "Settlement": {"hierarchy": "VC", "subClassOf": "meta:VC", "label": "结算单"},
            },
            "properties": {"meta": {}, "data": {}, "relations": {
                "settles_to": {"verb": "settles_to", "reverse": "settled_by", "label": "结算至",
                               "description": "收费单结算到结算单",
                               "domain": "ChargeBill", "range": "Settlement"},
            }},
            "relations": {}, "constraints": {}, "cardinality": {}, "profiles": {},
            "behaviors": {}, "axioms": {}, "build": {},
        }
        validate_py = ROOT / "agent/modules/knowledge/ontology/cli/scripts/validate.py"

        def run(rel_cb: str, rel_st: str, type_st: str = "Settlement"):
            with tempfile.TemporaryDirectory(prefix="domain-skill-path-") as tmp:
                docs = Path(tmp) / "docs"
                (docs / "knowledge" / "business").mkdir(parents=True)
                (docs / "ontology").mkdir(parents=True)
                (docs / "ontology" / "schema.json").write_text(
                    json.dumps(document, ensure_ascii=False), encoding="utf-8")

                def write(entity_id: str, type_id: str, relations: str = ""):
                    (docs / "knowledge" / "business" / f"{entity_id}.md").write_text(
                        "---\nontology:\n  version: 1\n"
                        f'  id: "{entity_id}"\n  type: "{type_id}"\n'
                        f'  title: "{entity_id}"\n  description: "已核实。"\n'
                        '  tags: ["business", "VC"]\n'
                        '  timestamp: "2026-12-10T00:00:00+08:00"\n  hierarchy: VC\n'
                        "---\n"
                        "<!-- markdownlint-disable-next-line MD025 -->\n"
                        f"# {entity_id}\n\n## 关系\n\n{relations}\n"
                        "## 跨视角\n\n## 详细说明\n\n内容\n",
                        encoding="utf-8")

                write("VC-CB", "ChargeBill", rel_cb)
                write("VC-ST", type_st, rel_st)
                env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
                       "PYTHONPATH": str(ROOT / "agent")}
                result = subprocess.run(
                    [sys.executable, "-B", str(validate_py), "--docs-dir", str(docs), "--json"],
                    capture_output=True, text=True, env=env,
                )
                return json.loads(result.stdout)

        good = run("- settles_to: VC-ST\n", "- settled_by: VC-CB\n")
        good_messages = [str(item) for item in good.get("messages", [])]
        self.assertFalse(any("type 与 hierarchy 不一致" in item for item in good_messages), good_messages)
        self.assertIn("relations.allowed: settles_to -> VC-ST", "\n".join(good_messages))

        missing = run("- settles_to: VC-ST\n", "")
        missing_messages = "\n".join(str(item) for item in missing.get("messages", []))
        self.assertIn("relations.reverse: 缺少 VC-ST.settled_by -> VC-CB", missing_messages)

        wrong = run("- settles_to: VC-ST\n", "- settled_by: VC-CB\n", type_st="ChargeBill")
        self.assertIn("relations.allowed: 不允许", "\n".join(str(item) for item in wrong.get("messages", [])))


if __name__ == "__main__":
    unittest.main()
