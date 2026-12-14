"""Meta/domain ontology composition and extension gates."""
from __future__ import annotations

import copy
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent / "scripts"
REPO_ROOT = Path(__file__).resolve().parents[4]
for path in (str(TESTS_DIR), str(SCRIPTS_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)

from ontology.compose import CompositionError, compose_schemas, validate_extension  # noqa: E402
from ontology import cli as cli_module  # noqa: E402
from ontology.schema import Schema, load_meta_schema, schema_source_hash  # noqa: E402
from ontology.status import ValidationStatus  # noqa: E402


def _domain_document(meta: Schema, *, repo_dir: str = "test-repo") -> dict:
    meta_iri = str(meta["namespace"]["ontology"])
    return {
        "schema_version": "2.0.0",
        "ontology_id": f"ai-knowledge/domain/{repo_dir}",
        "namespace": f"urn:ai-knowledge:domain:{repo_dir}:",
        "extends": {
            "id": meta["ontology_id"],
            "version": meta["schema_version"],
            "sha256": schema_source_hash(meta.path),
        },
        "classes": {
            "ChargeBill": {
                "label": "收费单",
                "hierarchy": "ENT",
                "subClassOf": f"{meta_iri}ENT",
                "properties": ["charge_amount"],
            }
        },
        "properties": {
            "meta": {},
            "data": {
                "charge_amount": {"label": "应收金额", "datatype": "xsd:decimal"},
            },
            "relations": {},
        },
        "relations": {},
        "constraints": {},
        "cardinality": {},
        "profiles": {},
        "behaviors": {},
        "axioms": {},
        "build": {},
    }


def _domain_schema(meta: Schema) -> Schema:
    return Schema(_domain_document(meta), Path("/tmp/domain/ontology/schema.json"))


class DomainCompositionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta = load_meta_schema(REPO_ROOT, "agent")
        cls.domain = _domain_schema(cls.meta)

    def test_matching_extends_composes_without_mutating_meta(self):
        before = copy.deepcopy(dict(self.meta.data))

        report = validate_extension(self.meta, self.domain)
        self.assertEqual(report.status, ValidationStatus.PASS)
        self.assertEqual(report.messages, ())

        composed = compose_schemas(self.meta, self.domain)
        self.assertIs(composed.meta, self.meta)
        self.assertIs(composed.domain, self.domain)
        self.assertEqual(composed.namespaces["domain"], self.domain["namespace"])
        self.assertEqual(composed.namespaces["meta"], self.meta["namespace"])
        self.assertIn("ChargeBill", composed.classes)
        self.assertEqual(composed.properties["data"]["charge_amount"]["datatype"], "xsd:decimal")
        self.assertEqual(dict(self.meta.data), before)

    def test_extends_mismatch_fails_for_id_version_and_sha256(self):
        for key, value in (
            ("id", "other/meta"),
            ("version", "1.0.0"),
            ("sha256", "0" * 64),
        ):
            with self.subTest(key=key):
                document = copy.deepcopy(dict(self.domain.data))
                document["extends"][key] = value
                domain = Schema(document, self.domain.path)
                report = validate_extension(self.meta, domain)
                self.assertEqual(report.status, ValidationStatus.FAIL)
                self.assertTrue(any(f"extends.{key}" in message for message in report.messages))

    def test_duplicate_domain_class_fails(self):
        document = copy.deepcopy(dict(self.domain.data))
        document["classes"]["ENT"] = {
            "label": "重复实体",
            "hierarchy": "ENT",
            "subClassOf": f"{self.meta['namespace']['ontology']}ENT",
        }
        report = validate_extension(self.meta, Schema(document, self.domain.path))
        self.assertEqual(report.status, ValidationStatus.FAIL)
        self.assertIn("classes.ENT duplicates a meta ontology class", report.messages)

    def test_overlapping_domain_namespace_fails(self):
        document = copy.deepcopy(dict(self.domain.data))
        document["namespace"] = f"{self.meta['namespace']['ontology']}domain:test:"
        report = validate_extension(self.meta, Schema(document, self.domain.path))
        self.assertEqual(report.status, ValidationStatus.FAIL)
        self.assertTrue(any("namespace overlaps" in message for message in report.messages))

    def test_hierarchy_and_subclass_must_match_one_meta_class(self):
        cases = (
            ("UNKNOWN", f"{self.meta['namespace']['ontology']}ENT", "hierarchy is not registered"),
            ("ENT", f"{self.meta['namespace']['ontology']}TBL", "must resolve to the meta ontology class ENT"),
        )
        for hierarchy, sub_class_of, expected in cases:
            with self.subTest(hierarchy=hierarchy, sub_class_of=sub_class_of):
                document = copy.deepcopy(dict(self.domain.data))
                document["classes"]["ChargeBill"]["hierarchy"] = hierarchy
                document["classes"]["ChargeBill"]["subClassOf"] = sub_class_of
                report = validate_extension(self.meta, Schema(document, self.domain.path))
                self.assertEqual(report.status, ValidationStatus.FAIL)
                self.assertTrue(any(expected in message for message in report.messages))

    def test_missing_domain_returns_not_run_with_init_guidance(self):
        report = validate_extension(self.meta, None)
        self.assertEqual(report.status, ValidationStatus.NOT_RUN)
        self.assertEqual(report.exit_code, 2)
        self.assertIn("schema init", " ".join(report.messages))

    def test_invalid_extension_cannot_be_composed(self):
        document = copy.deepcopy(dict(self.domain.data))
        document["extends"]["id"] = "other/meta"
        with self.assertRaises(CompositionError) as ctx:
            compose_schemas(self.meta, Schema(document, self.domain.path))
        self.assertEqual(ctx.exception.report.status, ValidationStatus.FAIL)

    def test_duplicate_relation_property_fails(self):
        document = copy.deepcopy(dict(self.domain.data))
        document["properties"]["relations"]["settles_to"] = {
            "label": "重复关系",
            "verb": "settles_to",
            "reverse": "settled_by",
        }
        report = validate_extension(self.meta, Schema(document, self.domain.path))
        self.assertEqual(report.status, ValidationStatus.FAIL)
        self.assertIn(
            "properties.relations.settles_to duplicates a meta ontology entry",
            report.messages,
        )

    def test_duplicate_behavior_id_fails(self):
        meta_document = copy.deepcopy(dict(self.meta.data))
        meta_document["behaviors"]["shared_behavior"] = {
            "label": "共享行为",
            "owner_class": "ENT",
            "kind": "lifecycle",
        }
        document = copy.deepcopy(dict(self.domain.data))
        document["behaviors"]["shared_behavior"] = {
            "label": "重复行为",
            "owner_class": "ChargeBill",
            "kind": "lifecycle",
        }
        report = validate_extension(
            Schema(meta_document, self.meta.path),
            Schema(document, self.domain.path),
        )
        self.assertEqual(report.status, ValidationStatus.FAIL)
        self.assertIn("behaviors.shared_behavior duplicates a meta ontology entry", report.messages)

    def test_duplicate_axiom_id_fails(self):
        meta_document = copy.deepcopy(dict(self.meta.data))
        meta_document["axioms"]["shared_axiom"] = {
            "kind": "disjointWith",
            "subject": "ENT",
            "object": "TBL",
            "scope": "meta",
            "source": "test",
            "rule_id": "test",
        }
        domain_axiom = {
            "kind": "subClassOf",
            "subject": "ChargeBill",
            "object": "ChargeBill",
            "scope": "domain",
            "source": "test",
            "rule_id": "test",
        }
        document = copy.deepcopy(dict(self.domain.data))
        document["axioms"]["shared_axiom"] = domain_axiom
        report = validate_extension(
            Schema(meta_document, self.meta.path),
            Schema(document, self.domain.path),
        )
        self.assertEqual(report.status, ValidationStatus.FAIL)
        self.assertIn("axioms.shared_axiom duplicates a meta ontology entry", report.messages)

    def test_all_conflicts_are_returned_in_stable_order(self):
        document = copy.deepcopy(dict(self.domain.data))
        document["namespace"] = f"{self.meta['namespace']['ontology']}domain:test:"
        document["classes"]["ENT"] = {
            "label": "重复实体",
            "hierarchy": "ENT",
            "subClassOf": f"{self.meta['namespace']['ontology']}ENT",
        }
        document["properties"]["data"]["amount"] = {"label": "重复金额", "datatype": "xsd:decimal"}
        report = validate_extension(self.meta, Schema(document, self.domain.path))
        self.assertEqual(report.status, ValidationStatus.FAIL)
        self.assertEqual(report.messages, tuple(sorted(report.messages)))
        self.assertGreaterEqual(len(report.messages), 3)

    def test_validate_cli_returns_fail_for_incompatible_extends(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc_dir = root / "docs"
            (doc_dir / "ontology").mkdir(parents=True)
            document = copy.deepcopy(dict(self.domain.data))
            document["extends"]["version"] = "1.0.0"
            (doc_dir / "ontology" / "schema.json").write_text(
                json.dumps(document, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                code = cli_module.main([
                    "validate",
                    "--docs-dir",
                    str(doc_dir),
                    "--schema",
                    str(self.meta.path),
                    "--json",
                ])
            self.assertEqual(code, 1)
            payload = json.loads(stdout.getvalue())
            self.assertEqual(payload["status"], "FAIL")
            self.assertIn("extends.version mismatch", json.dumps(payload))

    def test_behavior_on_meta_class_fails_without_domain_classes(self):
        document = copy.deepcopy(dict(self.domain.data))
        document["classes"] = {}
        document["behaviors"]["meta_behavior"] = {
            "label": "非法元类行为",
            "owner_class": "ENT",
            "kind": "action",
        }
        report = validate_extension(self.meta, Schema(document, self.domain.path))
        self.assertEqual(report.status, ValidationStatus.FAIL)
        self.assertTrue(any("must not be a meta ontology class" in item for item in report.messages))

    def test_property_id_collision_across_meta_groups_fails(self):
        document = copy.deepcopy(dict(self.domain.data))
        document["properties"]["data"]["full_id"] = {
            "label": "重复身份",
            "datatype": "xsd:string",
        }
        report = validate_extension(self.meta, Schema(document, self.domain.path))
        self.assertEqual(report.status, ValidationStatus.FAIL)
        self.assertTrue(any("properties.data.full_id" in item for item in report.messages))

    def test_top_level_relation_cannot_redefine_relationship_property(self):
        document = copy.deepcopy(dict(self.domain.data))
        document["relations"]["settles_to"] = {
            "label": "重复关系",
            "domain": "ChargeBill",
            "range": "ChargeBill",
        }
        report = validate_extension(self.meta, Schema(document, self.domain.path))
        self.assertEqual(report.status, ValidationStatus.FAIL)
        self.assertIn("relations.settles_to duplicates a meta ontology entry", report.messages)

    def test_valid_domain_disjoint_axiom_passes(self):
        document = copy.deepcopy(dict(self.domain.data))
        document["classes"]["Receipt"] = {
            "label": "收据",
            "hierarchy": "ENT",
            "subClassOf": f"{self.meta['namespace']['ontology']}ENT",
        }
        document["axioms"]["charge-bill-disjoint-receipt"] = {
            "kind": "disjointWith",
            "subject": "ChargeBill",
            "object": "Receipt",
            "scope": "domain",
            "source": "domain-schema",
            "rule_id": "domain.disjoint",
        }
        report = validate_extension(self.meta, Schema(document, self.domain.path))
        self.assertEqual(report.status, ValidationStatus.PASS, report.messages)

    def test_domain_type_name_cannot_shadow_meta_type(self):
        document = copy.deepcopy(dict(self.domain.data))
        document["classes"]["Entity"] = {
            "label": "非法重名",
            "hierarchy": "ENT",
            "subClassOf": f"{self.meta['namespace']['ontology']}ENT",
        }
        report = validate_extension(self.meta, Schema(document, self.domain.path))
        self.assertEqual(report.status, ValidationStatus.FAIL)
        self.assertIn("classes.Entity duplicates a meta ontology class", report.messages)

    def test_bare_meta_class_reference_is_rejected(self):
        document = copy.deepcopy(dict(self.domain.data))
        document["classes"]["ChargeBill"]["subClassOf"] = "ENT"
        report = validate_extension(self.meta, Schema(document, self.domain.path))
        self.assertEqual(report.status, ValidationStatus.FAIL)
        self.assertTrue(any("subClassOf must resolve" in item for item in report.messages))

    def test_domain_namespace_cannot_overlap_shacl_namespace(self):
        document = copy.deepcopy(dict(self.domain.data))
        document["namespace"] = self.meta["namespace"]["shacl"]
        report = validate_extension(self.meta, Schema(document, self.domain.path))
        self.assertEqual(report.status, ValidationStatus.FAIL)
        self.assertTrue(any("namespace overlaps" in item for item in report.messages))

    def test_missing_domain_class_map_fails_structurally(self):
        document = copy.deepcopy(dict(self.domain.data))
        del document["classes"]
        report = validate_extension(self.meta, Schema(document, self.domain.path))
        self.assertEqual(report.status, ValidationStatus.FAIL)
        self.assertIn("domain.classes must be an object", report.messages)

    def test_unknown_domain_top_level_key_fails_structurally(self):
        document = copy.deepcopy(dict(self.domain.data))
        document["identity"] = {"scoped_hosts": {}}
        report = validate_extension(self.meta, Schema(document, self.domain.path))
        self.assertEqual(report.status, ValidationStatus.FAIL)
        self.assertTrue(any("unexpected property identity" in item for item in report.messages))

    def test_null_domain_property_spec_fails_structurally(self):
        document = copy.deepcopy(dict(self.domain.data))
        document["properties"]["data"]["broken"] = None
        report = validate_extension(self.meta, Schema(document, self.domain.path))
        self.assertEqual(report.status, ValidationStatus.FAIL)
        self.assertTrue(any("properties.data.broken must be an object" in item for item in report.messages))

    def test_combined_hash_changes_with_domain_content(self):
        first = compose_schemas(self.meta, self.domain)
        document = copy.deepcopy(dict(self.domain.data))
        document["namespace"] = "urn:ai-knowledge:domain:other-repo:"
        second = compose_schemas(self.meta, Schema(document, self.domain.path))
        self.assertNotEqual(first.domain_source_hash, second.domain_source_hash)
        self.assertNotEqual(first.source_hash, second.source_hash)


if __name__ == "__main__":
    unittest.main()
