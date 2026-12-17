"""Named graph assembly and federation projection contracts."""
from __future__ import annotations

import copy
import json
import os
import shutil
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

import yaml
from rdflib import Literal, Namespace, URIRef
from rdflib.namespace import RDF

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent / "scripts"
REPO_ROOT = Path(__file__).resolve().parents[4]
for path in (str(TESTS_DIR), str(SCRIPTS_DIR), str(REPO_ROOT / "agent/dev/tooling/tools")):
    if path not in sys.path:
        sys.path.insert(0, path)

from ontology.graph import behavior_iri, build_graph_bundle, entity_iri
from ontology.model import GraphIRI
from ontology.schema import load_schema
from ontology.source import scan_sections
from ontology.status import ValidationStatus

AK = Namespace("https://ai-knowledge.local/ontology#")


def profile(id: str, hierarchy: str, type_name: str, title: str = "实体") -> dict:
    return {
        "ontology": {
            "version": 1,
            "id": id,
            "type": type_name,
            "title": title,
            "description": "已核实。",
            "tags": ["test", hierarchy],
            "timestamp": "2026-12-10T00:00:00+08:00",
            "hierarchy": hierarchy,
        }
    }


class GraphTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.schema = load_schema(REPO_ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.json")
        for layer in ("company", "solution", "system", "application"):
            (self.root / layer / "knowledge").mkdir(parents=True)
        self.config = {
            "repo_root": self.root,
            "doc_roots": [self.root / layer for layer in ("company", "solution", "system", "application")],
            "workspace": str(self.root),
        }

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write_entity(
        self,
        layer: str,
        relative: str,
        id: str,
        hierarchy: str,
        type_name: str,
        relations: str = "",
    ) -> Path:
        path = self.root / layer / "knowledge" / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        metadata = yaml.safe_dump(profile(id, hierarchy, type_name), allow_unicode=True, sort_keys=False)
        path.write_text(
            "---\n" + metadata + "---\n\n# 实体\n\n## 关系\n\n" + relations + "\n",
            encoding="utf-8",
        )
        return path

    def sources(self):
        values = []
        for doc_root in self.config["doc_roots"]:
            values.extend(scan_sections({
                "repo_root": self.root,
                "doc_root": doc_root,
                "knowledge_root": doc_root / "knowledge",
            }))
        return values

    def test_asserted_and_inferred_are_separate_named_graphs(self):
        self.write_entity("company", "VC-A/VC-A.md", "VC-A", "VC", "Value Chain")
        bundle = build_graph_bundle(self.config, self.schema, self.sources())
        names = {str(graph.identifier) for graph in bundle.dataset.graphs()}
        self.assertTrue(
            {
                GraphIRI.META.value,
                GraphIRI.DOMAIN.value,
                GraphIRI.ASSERTED.value,
                GraphIRI.INFERRED.value,
                GraphIRI.FEDERATION.value,
            }.issubset(names)
        )
        self.assertTrue(len(bundle.ontology) > 0)
        self.assertTrue(len(bundle.asserted) > 0)
        self.assertEqual(len(bundle.inferred), 0)
        self.assertFalse(any(bundle.inferred.triples((None, None, None))))

    def test_entity_iri_matches_uuid5_contract(self):
        id = "VC-A"
        expected = uuid.uuid5(uuid.UUID(self.schema["namespace"]["uuid5_namespace"]), id)
        self.assertEqual(
            str(entity_iri(self.schema, id)),
            f"urn:ai-knowledge:entity:{expected}",
        )

    def test_relation_targets_do_not_create_inferred_edges_without_owl_rules(self):
        source = self.write_entity("company", "VC-A/VC-A.md", "VC-A", "VC", "Value Chain")
        self.write_entity("company", "BD-A/BD-A.md", "BD-A", "BD", "Business Domain")
        source.write_text(
            source.read_text(encoding="utf-8").replace("## 关系\n", "## 关系\n\n- supported_by: BD-A\n"),
            encoding="utf-8",
        )
        bundle = build_graph_bundle(self.config, self.schema, self.sources())
        source_iri = entity_iri(self.schema, "VC-A")
        target_iri = entity_iri(self.schema, "BD-A")
        self.assertIn((source_iri, AK.supported_by, target_iri), bundle.asserted)
        self.assertNotIn((source_iri, AK.supported_by, target_iri), bundle.inferred)
        self.assertEqual(len(bundle.inferred), 0)

    def test_cross_layer_authoring_and_same_layer_bilateral_contracts(self):
        self.write_entity("company", "VC-A/VC-A.md", "VC-A", "VC", "Value Chain", "- supported_by: BD-A")
        self.write_entity("company", "BD-A/BD-A.md", "BD-A", "BD", "Business Domain", "- supports_to: VC-A")
        self.write_entity("solution", "SLN-A.md", "SLN-A", "SLN", "Solution")
        self.write_entity("system", "SYS-A/SYS-A.md", "SYS-A", "SYS", "System", "- implements_to: SLN-A")
        bundle = build_graph_bundle(self.config, self.schema, self.sources())
        messages = "\n".join(bundle.report.messages)
        self.assertIn("relations.reverse", messages)
        self.assertIn("relations.allowed", messages)
        self.assertEqual(bundle.report.status, ValidationStatus.PASS)

    def test_pd_uses_to_is_single_sided(self):
        self.write_entity("solution", "PD-A/PD-A.md", "PD-A", "PD", "Product", "- uses_to: SYS-A")
        self.write_entity("system", "SYS-A/SYS-A.md", "SYS-A", "SYS", "System")
        bundle = build_graph_bundle(self.config, self.schema, self.sources())
        self.assertEqual(bundle.report.status, ValidationStatus.PASS)
        self.assertIn("relations.reverse", "\n".join(bundle.report.messages))

    def test_app_mw_uses_lower_endpoint_only(self):
        self.write_entity("system", "APP-A/APP-A.md", "APP-A", "APP", "Application", "- uses_to: MW-A")
        self.write_entity("application", "MW-A/MW-A.md", "MW-A", "MW", "Middleware Binding")
        bundle = build_graph_bundle(self.config, self.schema, self.sources())
        self.assertEqual(bundle.report.status, ValidationStatus.PASS)
        self.assertIn("relations.allowed", "\n".join(bundle.report.messages))

    def test_duplicate_full_id_fails_instead_of_overwriting(self):
        self.write_entity("company", "VC-A/one.md", "VC-A", "VC", "Value Chain")
        self.write_entity("company", "VC-A/two.md", "VC-A", "VC", "Value Chain")
        bundle = build_graph_bundle(self.config, self.schema, self.sources())
        self.assertEqual(bundle.report.status, ValidationStatus.FAIL)
        self.assertIn("duplicate", "\n".join(bundle.report.messages).lower())
        self.assertEqual(len(bundle.entities), 1)
        self.assertFalse(tuple(bundle.inferred.triples((entity_iri(self.schema, "VC-A"), None, None))))

    def test_default_workspace_resolves_from_docsconfig_and_agent_configs(self):
        workspace = self.root.parent
        target_name = f"target-{self.root.name}"
        target = workspace / target_name / "docs"
        (target / "knowledge").mkdir(parents=True)
        home = self.root / "home"
        (home / ".agents").mkdir(parents=True)
        (home / ".agents" / "configs").write_text(f"WORK_SPACE={workspace}\n", encoding="utf-8")
        (self.root / ".docsconfig").write_text(
            f"AGENT_ROOT=~\nAGENT_DIR=.agents\nREPO_DIR={self.root.name}\nDOC_DIR=company\nKNOWLEDGE_TYPE=company\n",
            encoding="utf-8",
        )
        (self.root / "company" / "knowledge-links.yaml").write_text(
            "links:\n"
            "  - type: dependency\n"
            "    entity_ids: [\"PD-A\"]\n"
            "    target_layer: solution\n"
            "    repository: \"https://example.test/target.git\"\n"
            f"    path: \"${{WORK_SPACE}}/{target_name}\"\n"
            "    dir: \"docs\"\n"
            "    name: \"target\"\n",
            encoding="utf-8",
        )
        config = {key: value for key, value in self.config.items() if key != "workspace"}
        with mock.patch.dict(os.environ, {"HOME": str(home), "BASH": "/opt/homebrew/bin/bash"}):
            bundle = build_graph_bundle(config, self.schema, self.sources())
        self.assertEqual(bundle.federation_report.status, ValidationStatus.PASS)

    def test_federation_dir_traversal_and_empty_path_are_not_pass(self):
        target = self.root / "target"
        (target / "docs").mkdir(parents=True)
        (self.root / "company" / "knowledge-links.yaml").write_text(
            "links:\n"
            "  - type: dependency\n"
            "    entity_ids: [\"PD-A\"]\n"
            "    target_layer: solution\n"
            "    repository: \"https://example.test/target.git\"\n"
            "    path: \"${WORK_SPACE}/target\"\n"
            "    dir: \"../escape\"\n"
            "    name: \"escape\"\n"
            "  - type: dependency\n"
            "    entity_ids: [\"PD-B\"]\n"
            "    target_layer: solution\n"
            "    repository: \"https://example.test/empty.git\"\n"
            "    path: \"\"\n"
            "    dir: \"docs\"\n"
            "    name: \"empty\"\n",
            encoding="utf-8",
        )
        bundle = build_graph_bundle(self.config, self.schema, self.sources())
        self.assertNotEqual(bundle.federation_report.status, ValidationStatus.PASS)
        self.assertIn("federation", "\n".join(bundle.federation_report.messages))

    def test_federation_meta_omits_empty_optional_literals(self):
        links = self.root / "company" / "knowledge-links.yaml"
        links.write_text(
            "links:\n"
            "  - type: meta\n"
            "    repository: \"git@example.test:meta.git\"\n"
            "    path: \"${WORK_SPACE}/meta\"\n"
            "    dir: \"company\"\n",
            encoding="utf-8",
        )

        bundle = build_graph_bundle(self.config, self.schema, self.sources())

        self.assertFalse(any(isinstance(value, Literal) and str(value) == "" for triple in bundle.federation for value in triple))

    def test_federation_is_projected_from_knowledge_links(self):
        target = self.root / "target"
        (target / "docs" / "knowledge").mkdir(parents=True)
        links = self.root / "company" / "knowledge-links.yaml"
        links.write_text(
            "links:\n"
            "  - type: dependency\n"
            "    entity_ids: [\"PD-A\"]\n"
            "    target_layer: solution\n"
            "    repository: \"https://example.test/target.git\"\n"
            "    path: \"${WORK_SPACE}/target\"\n"
            "    dir: \"docs\"\n"
            "    name: \"target\"\n",
            encoding="utf-8",
        )
        bundle = build_graph_bundle(self.config, self.schema, self.sources())
        self.assertIn((None, RDF.type, AK.FederationLink), bundle.federation)
        self.assertEqual(bundle.federation_report.status, ValidationStatus.PASS)

    def test_missing_local_federation_target_fails(self):
        (self.root / "company" / "knowledge-links.yaml").write_text(
            "links:\n"
            "  - type: dependency\n"
            "    entity_ids: [\"PD-A\"]\n"
            "    target_layer: solution\n"
            "    repository: \"https://example.test/target.git\"\n"
            "    path: \"${WORK_SPACE}/missing\"\n"
            "    dir: \"docs\"\n"
            "    name: \"missing\"\n",
            encoding="utf-8",
        )
        bundle = build_graph_bundle(self.config, self.schema, self.sources())
        self.assertEqual(bundle.federation_report.status, ValidationStatus.FAIL)

    def test_unreadable_external_federation_target_is_unverified(self):
        (self.root / "company" / "knowledge-links.yaml").write_text(
            "links:\n"
            "  - type: dependency\n"
            "    entity_ids: [\"PD-A\"]\n"
            "    target_layer: solution\n"
            "    repository: \"https://example.test/external.git\"\n"
            "    path: \"https://example.test/external\"\n"
            "    dir: \"docs\"\n"
            "    name: \"external\"\n",
            encoding="utf-8",
        )
        bundle = build_graph_bundle(self.config, self.schema, self.sources())
        self.assertEqual(bundle.federation_report.status, ValidationStatus.UNVERIFIED)

    def test_no_path_or_similarity_guessing(self):
        self.write_entity("system", "APP-A/MS-Q/MS-Q.md", "APP-A/MS-Q", "MS", "Microservice", "- uses_to: MS-Q")
        self.write_entity("system", "APP-B/MS-Q/MS-Q.md", "APP-B/MS-Q", "MS", "Microservice")
        bundle = build_graph_bundle(self.config, self.schema, self.sources())
        self.assertEqual(bundle.report.status, ValidationStatus.FAIL)
        self.assertIn("目标不唯一", "\n".join(bundle.report.messages))
        self.assertEqual(len(bundle.inferred), 0)

    def test_workspace_uses_shared_resolver_not_a_second_parser(self):
        target = self.root / "target"
        (target / "docs").mkdir(parents=True)
        home = self.root / "home"
        (home / ".agents").mkdir(parents=True)
        (home / ".agents" / "configs").write_text(f"WORK_SPACE={self.root}\n", encoding="utf-8")
        (self.root / ".docsconfig").write_text(
            "AGENT_ROOT=~\nAGENT_DIR=.agents\nREPO_DIR=wrong\nDOC_DIR=company\nKNOWLEDGE_TYPE=company\n",
            encoding="utf-8",
        )
        (self.root / "company" / "knowledge-links.yaml").write_text(
            "links:\n"
            "  - type: dependency\n"
            "    entity_ids: [\"PD-A\"]\n"
            "    target_layer: solution\n"
            "    repository: \"https://example.test/target.git\"\n"
            "    path: \"${WORK_SPACE}/target\"\n"
            "    dir: \"docs\"\n"
            "    name: \"target\"\n",
            encoding="utf-8",
        )
        config = {key: value for key, value in self.config.items() if key != "workspace"}
        with mock.patch.dict(os.environ, {"HOME": str(home), "BASH": "/opt/homebrew/bin/bash"}):
            bundle = build_graph_bundle(config, self.schema, self.sources())
        self.assertEqual(bundle.federation_report.status, ValidationStatus.UNVERIFIED)


    @unittest.skipIf(os.name == "nt", "symlink permission semantics are platform-specific")
    def test_federation_path_and_symlink_escape_fail_closed(self):
        outside = self.root.parent / f"outside-{self.root.name}"
        (outside / "docs").mkdir(parents=True)
        self.addCleanup(shutil.rmtree, outside, ignore_errors=True)
        link = self.root / "escape-link"
        link.symlink_to(outside, target_is_directory=True)
        (self.root / "company" / "knowledge-links.yaml").write_text(
            "links:\n"
            "  - type: dependency\n"
            "    entity_ids: [\"PD-A\"]\n"
            "    target_layer: solution\n"
            "    repository: \"https://example.test/a.git\"\n"
            "    path: \"${WORK_SPACE}/../outside\"\n"
            "    dir: \"docs\"\n"
            "    name: \"traversal\"\n"
            "  - type: dependency\n"
            "    entity_ids: [\"PD-B\"]\n"
            "    target_layer: solution\n"
            "    repository: \"https://example.test/b.git\"\n"
            "    path: \"${WORK_SPACE}/escape-link\"\n"
            "    dir: \"docs\"\n"
            "    name: \"symlink\"\n",
            encoding="utf-8",
        )
        bundle = build_graph_bundle(self.config, self.schema, self.sources())
        messages = "\n".join(bundle.federation_report.messages)
        self.assertEqual(bundle.federation_report.status, ValidationStatus.FAIL)
        self.assertIn("path_traversal", messages)
        self.assertIn("escape-link", messages)
        self.assertNotIn("federation.path: ${WORK_SPACE}/escape-link", messages)


    @unittest.skipIf(os.name == "nt", "POSIX permissions are required to make a directory unreadable")
    def test_unreadable_local_federation_target_is_unverified(self):
        target = self.root / "unreadable"
        (target / "docs").mkdir(parents=True)
        os.chmod(target, 0)

        def restore_permissions():
            try:
                os.chmod(target, 0o700)
            except OSError:
                pass

        self.addCleanup(restore_permissions)
        (self.root / "company" / "knowledge-links.yaml").write_text(
            "links:\n"
            "  - type: dependency\n"
            "    entity_ids: [\"PD-A\"]\n"
            "    target_layer: solution\n"
            "    repository: \"https://example.test/local.git\"\n"
            "    path: \"${WORK_SPACE}/unreadable\"\n"
            "    dir: \"docs\"\n"
            "    name: \"unreadable\"\n",
            encoding="utf-8",
        )
        bundle = build_graph_bundle(self.config, self.schema, self.sources())
        self.assertEqual(bundle.federation_report.status, ValidationStatus.UNVERIFIED)
        self.assertIn("unreadable", "\n".join(bundle.federation_report.messages))



DOMAIN_CLASS_RECORD = {
    "hierarchy": "ChargeBill",
    "type": "Charge Bill",
    "perspective": "data",
    "layer": "system",
    "label": "收费单",
}

BEHAVIOR_DECLARATION = {
    "label": "提交收费单",
    "owner_class": "ChargeBill",
    "kind": "action",
    "inputs": ["ChargeBill"],
    "outputs": [],
    "preconditions": ["amount"],
    "effects": ["submitted"],
    "states": {
        "draft": {"label": "草稿", "initial": True, "invariants": ["amount"]},
        "submitted": {"label": "已提交", "final": True},
    },
    "transitions": {
        "submit": {
            "from": "draft",
            "to": "submitted",
            "event": "submit",
            "guard": ["amount"],
            "effects": ["submitted"],
            "rules": ["BR-1"],
        },
    },
    "process": "BP-CHARGING",
    "realizes": "UC-CHARGE-SUBMIT",
    "source": "domain-schema",
}


class BehaviorProjectionTests(unittest.TestCase):
    """behavior 声明只进入 TBox；不写 asserted，不新增第六图。"""

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        for layer in ("company", "solution", "system", "application"):
            (self.root / layer / "knowledge").mkdir(parents=True)
        self.config = {
            "repo_root": self.root,
            "doc_roots": [self.root / layer for layer in ("company", "solution", "system", "application")],
            "workspace": str(self.root),
        }

    def tearDown(self) -> None:
        self.temp.cleanup()

    def behavior_schema(self):
        data = json.loads((REPO_ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.json").read_text(encoding="utf-8"))
        data["classes"]["types"].append(dict(DOMAIN_CLASS_RECORD))
        data["profiles"]["entity"]["hierarchy_fields"]["ChargeBill"] = {
            "required": ["id"],
            "optional": [],
            "forbidden": [],
        }
        data["behaviors"] = {"submit": copy.deepcopy(BEHAVIOR_DECLARATION)}
        path = self.root / "schema.json"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return load_schema(path)

    def test_behavior_triples_stay_in_the_ontology_tbox(self):
        schema = self.behavior_schema()
        bundle = build_graph_bundle(self.config, schema, [])

        node = behavior_iri("submit")
        draft = URIRef(f"{node}/state/draft")
        submitted = URIRef(f"{node}/state/submitted")
        transition = URIRef(f"{node}/transition/submit")

        self.assertIn((node, RDF.type, AK.Behavior), bundle.ontology)
        self.assertIn((node, AK.behaviorId, Literal("submit")), bundle.ontology)
        self.assertIn((node, AK.ownerClass, AK["ChargeBill"]), bundle.ontology)
        self.assertIn((node, AK.kind, Literal("action")), bundle.ontology)
        self.assertIn((node, AK.process, Literal("BP-CHARGING")), bundle.ontology)
        self.assertIn((node, AK.realizes, Literal("UC-CHARGE-SUBMIT")), bundle.ontology)
        self.assertIn((node, AK.state, draft), bundle.ontology)
        self.assertIn((draft, RDF.type, AK.BehaviorState), bundle.ontology)
        self.assertIn((draft, AK.stateId, Literal("draft")), bundle.ontology)
        self.assertIn((draft, AK.initial, Literal(True)), bundle.ontology)
        self.assertIn((node, AK.transition, transition), bundle.ontology)
        self.assertIn((transition, RDF.type, AK.BehaviorTransition), bundle.ontology)
        self.assertIn((transition, AK["from"], draft), bundle.ontology)
        self.assertIn((transition, AK.to, submitted), bundle.ontology)
        self.assertIn((transition, AK.event, Literal("submit")), bundle.ontology)
        self.assertTrue(bundle.sources_for((node, RDF.type, AK.Behavior)))

        for graph in (bundle.asserted, bundle.inferred, bundle.federation):
            self.assertFalse(any(graph.triples((node, None, None))))
            self.assertFalse(any(graph.triples((None, None, node))))

    def test_behavior_projection_adds_no_sixth_graph(self):
        schema = self.behavior_schema()
        bundle = build_graph_bundle(self.config, schema, [])

        names = {str(graph.identifier) for graph in bundle.dataset.graphs()} - {"urn:x-rdflib:default"}
        self.assertEqual(names, {
            GraphIRI.META.value,
            GraphIRI.DOMAIN.value,
            GraphIRI.ASSERTED.value,
            GraphIRI.INFERRED.value,
            GraphIRI.FEDERATION.value,
        })

    def test_projection_rejects_dangling_transition_references(self):
        schema = self.behavior_schema()
        data = json.loads(json.dumps(schema.data))
        data["behaviors"]["submit"]["transitions"]["submit"]["to"] = "archived"

        with self.assertRaises(ValueError):
            build_graph_bundle(self.config, data, [])

    def test_schema_without_behaviors_projects_no_behavior_node(self):
        schema = load_schema(REPO_ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.json")
        bundle = build_graph_bundle(self.config, schema, [])

        self.assertFalse(any(bundle.ontology.triples((None, RDF.type, AK.Behavior))))


if __name__ == "__main__":
    unittest.main()
