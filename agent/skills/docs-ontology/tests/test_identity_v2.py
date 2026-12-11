"""Scoped identity and path round-trip contracts for Profile v2."""
from __future__ import annotations

from pathlib import Path
import sys
import unittest

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = Path(__file__).resolve().parents[4]
for path in (str(REPO_ROOT / "agent/scripts/tools"), str(TESTS_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)

from knowledge_validation.ontology_profile import parse_ontology_profile  # noqa: E402
from knowledge_validation.ontology_identity import (  # noqa: E402
    expected_relpath,
    resolve_entity_identity,
)
from knowledge_validation.identity import Catalog  # noqa: E402


TYPE_BY_HIERARCHY = {
    "VC": "Value Chain",
    "BD": "Business Domain",
    "CAP": "Business Capability",
    "BL": "Business Line",
    "BS": "Business Service",
    "BC": "Bounded Context",
    "AGG": "Aggregate",
    "AB": "Ability",
    "BSD-L1": "Business Subdomain",
    "BSD-L2": "Business Subdomain",
    "BSD-L3": "Business Subdomain",
    "PL": "Product Line",
    "PD": "Product",
    "BP": "Business Process",
    "BSP": "Business Subprocess",
    "PM": "Product Module",
    "FT": "Feature",
    "FR": "Functional Requirement",
    "UC": "Use Case",
    "BR": "Business Rule",
    "SLN": "Solution",
    "SYS": "System",
    "APP": "Application",
    "MS": "Microservice",
    "API": "API Endpoint",
    "MDG": "Master Data Domain",
    "DS": "Data Store",
    "ENT": "Entity",
    "TBL": "Data Table",
    "TPL": "Technical Platform",
    "TS": "Technical Service",
    "MW": "Middleware Binding",
    "CMP": "Component",
}


def profile(full_id, hierarchy, type_name=None):
    type_name = type_name or TYPE_BY_HIERARCHY[hierarchy]
    return parse_ontology_profile({"ontology": {
        "full_id": full_id,
        "type": type_name,
        "title": full_id,
        "description": "已核实定义",
        "timestamp": "2026-12-10T10:00:00+08:00",
        "hierarchy": hierarchy,
    }})


def v2_record(full_id, hierarchy, type_name, path, *, edges=(), root=Path("/test")):
    parsed = profile(full_id, hierarchy, type_name)
    return {
        "id": full_id.rsplit("/", 1)[-1],
        "full_id": full_id,
        "profile": parsed,
        "meta": {
            "full_id": full_id,
            "type": type_name,
            "hierarchy": hierarchy,
            "timestamp": parsed.timestamp,
        },
        "path": root / path,
        "root": root,
        "edges": list(edges),
        "declarations": {verb for verb, _target, _section in edges},
        "valid": True,
        "selected": True,
        "body": "",
    }


class IdentityV2Tests(unittest.TestCase):
    def test_app_full_id_is_global(self):
        value = profile("APP-EXAMPLE", "APP", "Application")
        path = Path("knowledge/application/SYS-EXAMPLE/APP-EXAMPLE/APP-EXAMPLE.md")
        identity = resolve_entity_identity(value, "system", path)
        self.assertEqual(identity.full_id, "APP-EXAMPLE")
        self.assertEqual(identity.local_id, "APP-EXAMPLE")
        self.assertEqual(identity.status, "PASS")

    def test_ms_api_full_id_is_host_scoped(self):
        ms = profile("APP-EXAMPLE/MS-EXAMPLE", "MS", "Microservice")
        api = profile("APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE", "API", "API Endpoint")
        self.assertEqual(resolve_entity_identity(ms, "system", Path("knowledge/application/APP-EXAMPLE/MS-EXAMPLE/MS-EXAMPLE.md")).full_id,
                         "APP-EXAMPLE/MS-EXAMPLE")
        self.assertEqual(resolve_entity_identity(api, "application", Path("knowledge/application/APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE/API-EXAMPLE.md")).full_id,
                         "APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE")

    def test_same_short_name_under_two_apps_does_not_merge(self):
        rows = [
            v2_record("APP-A", "APP", "Application", "knowledge/application/APP-A/APP-A.md"),
            v2_record("APP-B", "APP", "Application", "knowledge/application/APP-B/APP-B.md"),
            v2_record(
                "APP-A/MS-001", "MS", "Microservice",
                "knowledge/application/APP-A/MS-001/MS-001.md",
                edges=(("implements_to", "APP-A", "关系"),),
            ),
            v2_record(
                "APP-B/MS-001", "MS", "Microservice",
                "knowledge/application/APP-B/MS-001/MS-001.md",
                edges=(("implements_to", "APP-B", "关系"),),
            ),
        ]
        catalog = Catalog(rows)
        self.assertEqual(catalog.resolve("MS-001")[1], "AMBIGUOUS")
        self.assertEqual(catalog.resolve("APP-A/MS-001")[0]["path"], Path("/test/knowledge/application/APP-A/MS-001/MS-001.md"))
        self.assertEqual(catalog.resolve("APP-B/MS-001")[0]["path"], Path("/test/knowledge/application/APP-B/MS-001/MS-001.md"))

    def test_unique_v2_bare_ms_id_is_not_public_identity(self):
        app = v2_record("APP-A", "APP", "Application", "knowledge/application/SYS-A/APP-A/APP-A.md")
        ms = v2_record(
            "APP-A/MS-ONLY", "MS", "Microservice",
            "knowledge/application/SYS-A/APP-A/MS-ONLY/MS-ONLY.md",
            edges=(("implements_to", "APP-A", "关系"),),
        )
        catalog = Catalog([app, ms])
        self.assertEqual(catalog.resolve("MS-ONLY")[1], "UNVERIFIED")
        self.assertEqual(catalog.resolve("APP-A/MS-ONLY")[1], "PASS")

    def test_full_id_path_round_trip(self):
        value = profile("APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE", "API", "API Endpoint")
        expected = Path("knowledge/application/APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE/API-EXAMPLE.md")
        self.assertEqual(expected_relpath(value, "application"), expected)
        identity = resolve_entity_identity(value, "application", expected)
        self.assertEqual(identity.path, expected)
        self.assertEqual(identity.status, "PASS")

    def test_all_migration_path_rules_round_trip(self):
        cases = (
            ("application", "APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE", "API", "knowledge/application/APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE/API-EXAMPLE.md"),
            ("application", "TBL-EXAMPLE", "TBL", "knowledge/data/ENT-EXAMPLE/TBL-EXAMPLE.md"),
            ("application", "CMP-EXAMPLE", "CMP", "knowledge/technical/MW-EXAMPLE/CMP-EXAMPLE.md"),
            ("application", "MW-EXAMPLE", "MW", "knowledge/technical/MW-EXAMPLE/MW-EXAMPLE.md"),
            ("company", "BD-EXAMPLE", "BD", "knowledge/business/BD/BD-EXAMPLE/BD-EXAMPLE.md"),
            ("company", "BSD-EXAMPLE", "BSD-L1", "knowledge/business/BD/BD-EXAMPLE/BSD-EXAMPLE.md"),
            ("company", "BL-EXAMPLE", "BL", "knowledge/business/BL/BL-EXAMPLE.md"),
            ("company", "CAP-EXAMPLE", "CAP", "knowledge/business/VC-EXAMPLE/CAP/CAP-EXAMPLE.md"),
            ("company", "VC-EXAMPLE", "VC", "knowledge/business/VC-EXAMPLE/VC-EXAMPLE.md"),
            ("company", "TPL-EXAMPLE", "TPL", "knowledge/technical/TPL/TPL-EXAMPLE.md"),
            ("solution", "SLN-EXAMPLE", "SLN", "knowledge/application/SLN-EXAMPLE.md"),
            ("solution", "BSD-EXAMPLE-L2", "BSD-L2", "knowledge/business/BSD-EXAMPLE/BSD-EXAMPLE-L2/BSD-EXAMPLE-L2.md"),
            ("solution", "MDG-EXAMPLE", "MDG", "knowledge/data/MDG-EXAMPLE.md"),
            ("solution", "BP-EXAMPLE", "BP", "knowledge/product/BP/BP-EXAMPLE.md"),
            ("solution", "BSP-EXAMPLE", "BSP", "knowledge/product/BP/BSP-EXAMPLE.md"),
            ("solution", "PD-EXAMPLE", "PD", "knowledge/product/PL-EXAMPLE/PD-EXAMPLE.md"),
            ("solution", "PL-EXAMPLE", "PL", "knowledge/product/PL-EXAMPLE/PL-EXAMPLE.md"),
            ("solution", "TS-EXAMPLE", "TS", "knowledge/technical/TS/TS-EXAMPLE.md"),
            ("system", "SYS-EXAMPLE", "SYS", "knowledge/application/SYS-EXAMPLE/SYS-EXAMPLE.md"),
            ("system", "APP-EXAMPLE", "APP", "knowledge/application/SYS-EXAMPLE/APP-EXAMPLE/APP-EXAMPLE.md"),
            ("system", "APP-EXAMPLE/MS-EXAMPLE", "MS", "knowledge/application/SYS-EXAMPLE/APP-EXAMPLE/MS-EXAMPLE/MS-EXAMPLE.md"),
            ("system", "BSD-EXAMPLE-L3", "BSD-L3", "knowledge/business/BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BSD-EXAMPLE-L3.md"),
            ("system", "BC-EXAMPLE", "BC", "knowledge/business/BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/BC-EXAMPLE.md"),
            ("system", "AGG-EXAMPLE", "AGG", "knowledge/business/BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/AGG-EXAMPLE/AGG-EXAMPLE.md"),
            ("system", "AB-EXAMPLE", "AB", "knowledge/business/BSD-EXAMPLE-L2/BSD-EXAMPLE-L3/BC-EXAMPLE/AGG-EXAMPLE/AB-EXAMPLE.md"),
            ("system", "DS-EXAMPLE", "DS", "knowledge/data/MDG-EXAMPLE/DS-EXAMPLE/DS-EXAMPLE.md"),
            ("system", "ENT-EXAMPLE", "ENT", "knowledge/data/MDG-EXAMPLE/DS-EXAMPLE/ENT-EXAMPLE.md"),
            ("system", "PM-EXAMPLE", "PM", "knowledge/product/PD-EXAMPLE/PM-EXAMPLE/PM-EXAMPLE.md"),
            ("system", "FT-EXAMPLE", "FT", "knowledge/product/PD-EXAMPLE/PM-EXAMPLE/FT-EXAMPLE/FT-EXAMPLE.md"),
            ("system", "FR-EXAMPLE", "FR", "knowledge/product/PD-EXAMPLE/PM-EXAMPLE/FT-EXAMPLE/FR-EXAMPLE/FR-EXAMPLE.md"),
            ("system", "UC-EXAMPLE", "UC", "knowledge/product/PD-EXAMPLE/PM-EXAMPLE/FT-EXAMPLE/FR-EXAMPLE/UC-EXAMPLE.md"),
            ("system", "BR-EXAMPLE", "BR", "knowledge/product/PD-EXAMPLE/PM-EXAMPLE/FT-EXAMPLE/FR-EXAMPLE/BR-EXAMPLE.md"),
        )
        self.assertEqual(len(cases), 32)
        for layer, full_id, hierarchy, path in cases:
            with self.subTest(layer=layer, hierarchy=hierarchy, full_id=full_id):
                identity = resolve_entity_identity(profile(full_id, hierarchy), layer, Path(path))
                self.assertEqual(identity.status, "PASS", identity.evidence)
                self.assertEqual(identity.full_id, full_id)

    def test_unknown_host_is_unverified(self):
        value = profile("APP-UNKNOWN/MS-001", "MS", "Microservice")
        row = v2_record(
            "APP-UNKNOWN/MS-001", "MS", "Microservice",
            "knowledge/application/APP-UNKNOWN/MS-001/MS-001.md",
            edges=(("implements_to", "APP-UNKNOWN", "关系"),),
        )
        catalog = Catalog([row])
        self.assertEqual(catalog.resolve("APP-UNKNOWN/MS-001")[1], "UNVERIFIED")
        self.assertEqual(resolve_entity_identity(value, "system", Path("knowledge/application/MS-001/MS-001.md")).status,
                         "UNVERIFIED")


if __name__ == "__main__":
    unittest.main()
