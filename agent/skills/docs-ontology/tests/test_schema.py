"""Schema SSOT contract tests."""
from __future__ import annotations

import copy
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = TESTS_DIR.parent / "scripts"
REPO_ROOT = Path(__file__).resolve().parents[4]
SCHEMA_PATH = REPO_ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.json"
META_SCHEMA_PATH = REPO_ROOT / "agent/modules/knowledge/ontology/model/schemas/schema.schema.json"
LEGACY_SCHEMA_PATH = REPO_ROOT / "agent/dev/migrations/ontology-v1/fixtures/schema.json"
LEGACY_SCHEMA_FILES = (
    REPO_ROOT / "agent/modules/knowledge/ontology/model/contracts/glossary.md",
    REPO_ROOT / "agent/modules/knowledge/ontology/model/contracts/relations.md",
    REPO_ROOT / "agent/modules/knowledge/ontology/model/contracts/governance.md",
    REPO_ROOT / "agent/modules/knowledge/instance/contracts/perspective-meta.md",
)
for path in (str(TESTS_DIR), str(SCRIPTS_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)

from ontology.schema import (  # noqa: E402
    derive_axioms,
    load_legacy_schema,
    load_schema,
    validate_axioms,
    validate_behaviors,
    validate_legacy_schema,
    validate_timestamp,
)
from support import assert_json_schema  # noqa: E402


class SchemaContractTests(unittest.TestCase):
    def test_schema_v2_top_level_contract(self):
        schema = load_schema(SCHEMA_PATH)
        required = {"properties", "behaviors", "axioms"}
        self.assertTrue(required.issubset(set(schema)))
        self.assertEqual(schema["version"], "2.0.0")
        self.assertEqual(set(schema["properties"]), {"meta", "data", "relations"})
        self.assertNotIn("verbs", schema["properties"])
        self.assertEqual(schema["graphs"], {
            "meta": "urn:ai-knowledge:graph:meta",
            "domain": "urn:ai-knowledge:graph:domain",
            "asserted": "urn:ai-knowledge:graph:asserted",
            "inferred": "urn:ai-knowledge:graph:inferred",
            "federation": "urn:ai-knowledge:graph:federation",
        })

    def test_legacy_schema_top_level_contract(self):
        schema = load_legacy_schema(LEGACY_SCHEMA_PATH)
        required = {
            "version",
            "namespace",
            "graphs",
            "classes",
            "properties",
            "relations",
            "cardinality",
            "profiles",
            "build",
        }
        self.assertTrue(required.issubset(set(schema)))
        self.assertEqual(schema["version"], "1.0.0")
        self.assertEqual(schema["graphs"], {
            "ontology": "urn:ai-knowledge:graph:ontology",
            "asserted": "urn:ai-knowledge:graph:asserted",
            "inferred": "urn:ai-knowledge:graph:inferred",
            "federation": "urn:ai-knowledge:graph:federation",
        })
        metadata_fields = schema["profiles"]["entity"]["metadata_fields"]
        self.assertEqual(
            {name for name, spec in metadata_fields.items() if spec.get("required") is True},
            {"id", "type", "title", "description", "timestamp", "hierarchy"},
        )
        validate_legacy_schema(dict(schema))

    def test_load_schema_rejects_legacy_schema(self):
        with self.assertRaises(ValueError):
            load_schema(LEGACY_SCHEMA_PATH)

    def test_schema_conforms_to_meta_schema(self):
        schema = dict(load_schema(SCHEMA_PATH))
        meta = json.loads(META_SCHEMA_PATH.read_text(encoding="utf-8"))
        self.assertEqual(meta["$schema"], "https://json-schema.org/draft/2020-12/schema")
        assert_json_schema(schema, meta, meta)

    def _schema_variant(self, tmp: Path, name: str, mutate) -> Path:
        data = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        mutate(data)
        path = tmp / name
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return path

    def test_load_schema_rejects_invalid_graph_iri(self):
        for graph_name in ("meta", "domain", "asserted", "inferred", "federation"):
            def mutate(data, name=graph_name):
                data["graphs"][name] = f"urn:wrong:{name}"
            with self.subTest(graph=graph_name), tempfile.TemporaryDirectory() as tmp:
                path = self._schema_variant(Path(tmp), "schema.json", mutate)
                with self.assertRaises(ValueError):
                    load_schema(path)

    def test_load_schema_rejects_invalid_hash_algorithms(self):
        mutations = {
            "source_hash_algorithm": lambda data: data["build"].__setitem__("source_hash_algorithm", "sha1"),
            "build_id_algorithm": lambda data: data["build"]["build_id"].__setitem__("algorithm", "sha1"),
        }
        for name, mutate in mutations.items():
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                path = self._schema_variant(Path(tmp), "schema.json", mutate)
                with self.assertRaises(ValueError):
                    load_schema(path)

    def test_load_schema_rejects_nested_additional_properties(self):
        with tempfile.TemporaryDirectory() as tmp:
            def mutate(data):
                data["classes"]["types"][0]["unexpected"] = True
            path = self._schema_variant(Path(tmp), "schema.json", mutate)
            with self.assertRaises(ValueError):
                load_schema(path)

    def test_load_schema_rejects_invalid_build_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            def mutate(data):
                data["build"]["metadata"] = ["source_hash", "build_id"]
            path = self._schema_variant(Path(tmp), "schema.json", mutate)
            with self.assertRaises(ValueError):
                load_schema(path)

    def test_load_schema_rejects_additional_properties(self):
        with tempfile.TemporaryDirectory() as tmp:
            def mutate(data):
                data["unexpected"] = True
            path = self._schema_variant(Path(tmp), "schema.json", mutate)
            with self.assertRaises(ValueError):
                load_schema(path)

    def test_naive_timestamp_is_rejected(self):
        validate_timestamp("2026-12-10T10:00:00Z")
        validate_timestamp("2026-12-10T10:00:00+08:00")
        with self.assertRaises(ValueError):
            validate_timestamp("2026-12-10T10:00:00")
        with self.assertRaises(ValueError):
            validate_timestamp("2026-12-10")

    def test_bsd_hierarchies_are_concrete(self):
        schema = load_schema(SCHEMA_PATH)
        bsd = next(item for item in schema["classes"]["types"] if item["hierarchy"] == "BSD")
        self.assertTrue(bsd["abstract"])
        self.assertEqual(
            [f"BSD-L{item['level']}" for item in bsd["levels"]],
            ["BSD-L1", "BSD-L2", "BSD-L3"],
        )
        profile_hierarchies = set(schema["profiles"]["entity"]["hierarchy_fields"])
        self.assertTrue({"BSD-L1", "BSD-L2", "BSD-L3"}.issubset(profile_hierarchies))
        self.assertNotIn("BSD", profile_hierarchies)

    def test_legacy_schema_blocks_are_absent(self):
        for path in LEGACY_SCHEMA_FILES:
            self.assertIsNone(
                re.search(r"<!--\s*ai-knowledge:schema:[^>]+-->", path.read_text(encoding="utf-8")),
                str(path),
            )


DOMAIN_CLASS_RECORD = {
    "hierarchy": "ChargeBill",
    "type": "Charge Bill",
    "perspective": "data",
    "layer": "system",
    "label": "收费单",
}


def valid_behavior(**overrides) -> dict:
    """Return one complete behavior declaration for contract tests."""
    spec = {
        "label": "提交收费单",
        "owner_class": "ChargeBill",
        "kind": "action",
        "inputs": ["ChargeBill"],
        "outputs": [],
        "preconditions": [],
        "effects": [],
        "states": {
            "draft": {"label": "草稿", "initial": True, "invariants": []},
            "submitted": {"label": "已提交", "final": True},
        },
        "transitions": {
            "submit": {
                "from": "draft",
                "to": "submitted",
                "event": "submit",
                "guard": [],
                "effects": [],
                "rules": [],
            },
        },
        "process": "BP-CHARGING",
        "realizes": "UC-CHARGE-SUBMIT",
        "source": "domain-schema",
    }
    spec.update(overrides)
    return spec


class BehaviorContractTests(unittest.TestCase):
    """behaviors 声明模型：JSON Schema 与运行时 validator 必须同契约。"""

    def setUp(self) -> None:
        self.base = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        self.meta = json.loads(META_SCHEMA_PATH.read_text(encoding="utf-8"))

    def _schema_with_behaviors(self, behaviors, *, classes=(DOMAIN_CLASS_RECORD,)):
        data = copy.deepcopy(self.base)
        for record in classes:
            data["classes"]["types"].append(dict(record))
            data["profiles"]["entity"]["hierarchy_fields"].setdefault(
                record["hierarchy"],
                {"required": ["id"], "optional": [], "forbidden": []},
            )
        data["behaviors"] = behaviors
        return data

    def _write(self, tmp: str, data, name: str = "schema.json") -> Path:
        path = Path(tmp) / name
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return path

    def test_valid_behavior_passes_json_schema_and_validator(self):
        data = self._schema_with_behaviors({"submit": valid_behavior()})

        validate_behaviors(data)
        assert_json_schema(data["behaviors"], self.meta["properties"]["behaviors"], self.meta)
        with tempfile.TemporaryDirectory() as tmp:
            schema = load_schema(self._write(tmp, data))
        self.assertEqual(set(schema["behaviors"]), {"submit"})
        self.assertEqual(schema["behaviors"]["submit"]["owner_class"], "ChargeBill")

    def test_unknown_owner_class_fails(self):
        data = self._schema_with_behaviors({"submit": valid_behavior(owner_class="NoSuchClass")})

        with self.assertRaises(ValueError):
            validate_behaviors(data)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                load_schema(self._write(tmp, data))

    def test_transition_referencing_missing_state_fails(self):
        for field in ("from", "to"):
            with self.subTest(field=field):
                transition = dict(valid_behavior()["transitions"]["submit"])
                transition[field] = "archived"
                data = self._schema_with_behaviors({
                    "submit": valid_behavior(transitions={"submit": transition}),
                })
                with self.assertRaises(ValueError):
                    validate_behaviors(data)
                with tempfile.TemporaryDirectory() as tmp:
                    with self.assertRaises(ValueError):
                        load_schema(self._write(tmp, data))

    def test_meta_class_owner_fails_for_domain_scope(self):
        data = self._schema_with_behaviors({"submit": valid_behavior(owner_class="ENT")})

        validate_behaviors(data, scope="meta")
        with self.assertRaises(ValueError):
            validate_behaviors(data, scope="domain")

    def test_domain_class_owner_is_allowed_for_domain_scope(self):
        data = self._schema_with_behaviors({"submit": valid_behavior()})

        validate_behaviors(data, scope="domain")

    def test_behavior_structure_is_constrained_by_both_layers(self):
        mutations = {
            "unknown_property": lambda spec: spec.__setitem__("unexpected", True),
            "missing_label": lambda spec: spec.pop("label"),
            "missing_owner_class": lambda spec: spec.pop("owner_class"),
            "missing_kind": lambda spec: spec.pop("kind"),
            "empty_label": lambda spec: spec.__setitem__("label", ""),
            "state_initial_not_boolean": lambda spec: spec["states"]["draft"].__setitem__("initial", "yes"),
            "state_missing_label": lambda spec: spec["states"]["draft"].pop("label"),
            "state_unknown_property": lambda spec: spec["states"]["draft"].__setitem__("unexpected", 1),
            "transition_missing_to": lambda spec: spec["transitions"]["submit"].pop("to"),
            "transition_guard_not_array": lambda spec: spec["transitions"]["submit"].__setitem__("guard", "x"),
            "inputs_not_array": lambda spec: spec.__setitem__("inputs", "ChargeBill"),
            "inputs_duplicate": lambda spec: spec.__setitem__("inputs", ["ChargeBill", "ChargeBill"]),
            "inputs_blank_item": lambda spec: spec.__setitem__("inputs", [""]),
            "process_not_string": lambda spec: spec.__setitem__("process", 7),
        }
        for name, mutate in mutations.items():
            with self.subTest(mutation=name):
                spec = valid_behavior()
                mutate(spec)
                behaviors = {"submit": spec}
                with self.assertRaises(AssertionError):
                    assert_json_schema(behaviors, self.meta["properties"]["behaviors"], self.meta)
                with self.assertRaises(ValueError):
                    validate_behaviors(self._schema_with_behaviors(behaviors))

    def test_bp_bsp_uc_classes_are_preserved(self):
        schema = load_schema(SCHEMA_PATH)
        production = {
            item["hierarchy"]: item for item in schema["classes"]["types"]
            if item["hierarchy"] in {"BP", "BSP", "UC"}
        }
        self.assertEqual(set(production), {"BP", "BSP", "UC"})
        self.assertEqual(schema["behaviors"], {})

        data = self._schema_with_behaviors({"submit": valid_behavior()})
        after = {item["hierarchy"]: item for item in data["classes"]["types"]
                 if item["hierarchy"] in {"BP", "BSP", "UC"}}
        self.assertEqual(after, production)
        validate_behaviors(data)
        self.assertEqual(data["behaviors"]["submit"]["process"], "BP-CHARGING")
        self.assertEqual(data["behaviors"]["submit"]["realizes"], "UC-CHARGE-SUBMIT")



AXIOM_KINDS = (
    "subClassOf",
    "subPropertyOf",
    "inverseOf",
    "domain",
    "range",
    "disjointWith",
    "equivalentClass",
    "equivalentProperty",
)
DERIVABLE_AXIOM_KINDS = ("subClassOf", "subPropertyOf", "inverseOf", "domain", "range")


def valid_axiom(**overrides) -> dict:
    """Return one complete explicit axiom declaration for contract tests."""
    spec = {
        "kind": "disjointWith",
        "subject": "ENT",
        "object": "DS",
        "scope": "meta",
        "source": "meta-schema",
        "rule_id": "meta.axiom.ent-disjoint-ds",
    }
    spec.update(overrides)
    return spec


class AxiomContractTests(unittest.TestCase):
    """axioms 公理模型：JSON Schema 与运行时 validator 必须同契约。"""

    def setUp(self) -> None:
        self.base = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        self.meta = json.loads(META_SCHEMA_PATH.read_text(encoding="utf-8"))

    def _schema_with_axioms(self, axioms):
        data = copy.deepcopy(self.base)
        data["axioms"] = axioms
        return data

    def _domain_schema(self, axioms):
        data = copy.deepcopy(self.base)
        record = dict(DOMAIN_CLASS_RECORD)
        data["classes"]["types"].append(record)
        data["profiles"]["entity"]["hierarchy_fields"].setdefault(
            record["hierarchy"],
            {"required": ["id"], "optional": [], "forbidden": []},
        )
        data["axioms"] = axioms
        return data

    def _write(self, tmp: str, data, name: str = "schema.json") -> Path:
        path = Path(tmp) / name
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return path

    def test_valid_axiom_passes_json_schema_and_validator(self):
        data = self._schema_with_axioms({"ent-disjoint-ds": valid_axiom()})

        validate_axioms(data)
        assert_json_schema(data["axioms"], self.meta["properties"]["axioms"], self.meta)
        with tempfile.TemporaryDirectory() as tmp:
            schema = load_schema(self._write(tmp, data))
        self.assertEqual(set(schema["axioms"]), {"ent-disjoint-ds"})
        self.assertEqual(schema["axioms"]["ent-disjoint-ds"]["kind"], "disjointWith")

    def test_production_schema_declares_no_explicit_axiom(self):
        schema = load_schema(SCHEMA_PATH)
        self.assertEqual(schema["axioms"], {})
        derived = derive_axioms(schema)
        self.assertEqual({axiom.kind for axiom in derived}, {"subClassOf", "inverseOf", "domain", "range"})
        self.assertTrue(all(axiom.derived for axiom in derived))
        self.assertEqual(len({axiom.axiom_id for axiom in derived}), len(derived))

    def test_axiom_structure_is_constrained_by_both_layers(self):
        mutations = {
            "unknown_property": lambda spec: spec.__setitem__("unexpected", True),
            "missing_kind": lambda spec: spec.pop("kind"),
            "missing_subject": lambda spec: spec.pop("subject"),
            "missing_object": lambda spec: spec.pop("object"),
            "missing_scope": lambda spec: spec.pop("scope"),
            "missing_source": lambda spec: spec.pop("source"),
            "missing_rule_id": lambda spec: spec.pop("rule_id"),
            "empty_subject": lambda spec: spec.__setitem__("subject", ""),
            "unknown_kind": lambda spec: spec.__setitem__("kind", "sameAs"),
            "unknown_scope": lambda spec: spec.__setitem__("scope", "asserted"),
            "rule_id_not_string": lambda spec: spec.__setitem__("rule_id", 7),
            "subject_not_string": lambda spec: spec.__setitem__("subject", ["ENT"]),
        }
        for name, mutate in mutations.items():
            with self.subTest(mutation=name):
                spec = valid_axiom()
                mutate(spec)
                axioms = {"ent-disjoint-ds": spec}
                with self.assertRaises(AssertionError):
                    assert_json_schema(axioms, self.meta["properties"]["axioms"], self.meta)
                with self.assertRaises(ValueError):
                    validate_axioms(self._schema_with_axioms(axioms))

    def test_axiom_entry_must_be_an_object(self):
        data = self._schema_with_axioms({"ent-disjoint-ds": "disjointWith"})
        with self.assertRaises(AssertionError):
            assert_json_schema(data["axioms"], self.meta["properties"]["axioms"], self.meta)
        with self.assertRaises(ValueError):
            validate_axioms(data)

    def test_unknown_class_reference_fails(self):
        for field in ("subject", "object"):
            with self.subTest(field=field):
                data = self._schema_with_axioms({"ent-disjoint-ds": valid_axiom(**{field: "NoSuchClass"})})
                with self.assertRaises(ValueError):
                    validate_axioms(data)
                with tempfile.TemporaryDirectory() as tmp:
                    with self.assertRaises(ValueError):
                        load_schema(self._write(tmp, data))

    def test_unknown_property_reference_fails(self):
        data = self._schema_with_axioms({
            "parent-inverse": valid_axiom(kind="inverseOf", subject="parent", object="no_such_reverse"),
        })
        with self.assertRaises(ValueError):
            validate_axioms(data)

    def test_abox_subject_or_object_fails(self):
        abox_terms = (
            "urn:ai-knowledge:entity:6f2f1c68-0000-5000-8000-000000000000",
            "APP-A/MS-A/API-A",
        )
        for field in ("subject", "object"):
            for term in abox_terms:
                with self.subTest(field=field, term=term):
                    data = self._schema_with_axioms({"abox": valid_axiom(**{field: term})})
                    with self.assertRaises(ValueError):
                        validate_axioms(data)

    def test_explicit_axiom_duplicating_a_derived_axiom_fails(self):
        data = self._schema_with_axioms({
            "bsd-l1-subclass": valid_axiom(kind="subClassOf", subject="BSD-L1", object="BSD"),
        })
        with self.assertRaises(ValueError):
            validate_axioms(data)

    def test_two_explicit_axioms_with_the_same_statement_fail(self):
        data = self._schema_with_axioms({
            "ent-disjoint-ds": valid_axiom(),
            "ent-disjoint-ds-copy": valid_axiom(rule_id="meta.axiom.ent-disjoint-ds-copy"),
        })
        with self.assertRaises(ValueError):
            validate_axioms(data)

    def test_axiom_scope_must_match_the_validated_layer(self):
        data = self._schema_with_axioms({"ent-disjoint-ds": valid_axiom(scope="domain")})
        with self.assertRaises(ValueError):
            validate_axioms(data)

    def test_domain_scope_axiom_with_meta_class_subject_fails(self):
        data = self._domain_schema({
            "domain-subclass": valid_axiom(kind="subClassOf", subject="ENT", object="ChargeBill", scope="domain"),
        })
        with self.assertRaises(ValueError):
            validate_axioms(data, scope="domain")

    def test_domain_scope_axiom_with_meta_class_object_fails(self):
        data = self._domain_schema({
            "domain-uses-to": valid_axiom(kind="domain", subject="uses_to", object="ENT", scope="domain"),
        })
        with self.assertRaises(ValueError):
            validate_axioms(data, scope="domain")

    def test_domain_scope_axiom_with_domain_class_passes(self):
        data = self._domain_schema({
            "domain-uses-to": valid_axiom(kind="domain", subject="uses_to", object="ChargeBill", scope="domain"),
        })
        validate_axioms(data, scope="domain")

    def test_derived_axiom_ids_are_stable(self):
        schema = load_schema(SCHEMA_PATH)
        self.assertEqual(derive_axioms(schema), derive_axioms(schema))
        reordered = copy.deepcopy(self.base)
        reordered["properties"]["relations"] = dict(
            reversed(list(self.base["properties"]["relations"].items()))
        )
        self.assertEqual(
            {axiom.axiom_id for axiom in derive_axioms(reordered)},
            {axiom.axiom_id for axiom in derive_axioms(schema)},
        )


if __name__ == "__main__":
    unittest.main()
