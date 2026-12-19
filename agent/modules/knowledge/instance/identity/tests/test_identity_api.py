"""Identity package tests: scoped ids, host chain, no engine/storage imports."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

_AGENT = Path(__file__).resolve().parents[5]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.instance.identity import (  # noqa: E402
    Catalog,
    IdentityError,
    identity,
    kind,
    node_key,
)


def v2_row(full_id: str, hierarchy: str, path: str, edges=()):
    local = full_id.rsplit("/", 1)[-1]
    return {
        "path": Path(path),
        "root": Path("/test"),
        "edges": list(edges),
        "valid": True,
        "id": full_id,
        "local_id": local,
        "profile": type("P", (), {"id": full_id, "local_id": local, "hierarchy": hierarchy, "legacy": False})(),
    }


class IdentityApiTests(unittest.TestCase):
    def test_scoped_identity_and_host_chain(self):
        self.assertEqual(identity("MS-order", "APP-a"), "APP-a/MS-order")
        self.assertEqual(identity("API-001", "APP-a/MS-order"), "APP-a/MS-order/API-001")
        with self.assertRaises(IdentityError):
            identity("MS-order", "")
        with self.assertRaises(IdentityError):
            identity("API-001", "APP-a")
        with self.assertRaises(IdentityError):
            identity("VC-a", "APP-a")

    def test_same_local_name_under_two_apps_does_not_merge(self):
        rows = [
            v2_row("APP-A", "APP", "knowledge/application/APP-A/APP-A.md"),
            v2_row("APP-B", "APP", "knowledge/application/APP-B/APP-B.md"),
            v2_row("APP-A/MS-001", "MS", "knowledge/application/APP-A/MS-001/MS-001.md",
                   edges=(("implements_to", "APP-A", "关系"),)),
            v2_row("APP-B/MS-001", "MS", "knowledge/application/APP-B/MS-001/MS-001.md",
                   edges=(("implements_to", "APP-B", "关系"),)),
        ]
        catalog = Catalog(rows)
        self.assertEqual(catalog.resolve("MS-001")[1], "AMBIGUOUS")
        self.assertEqual(catalog.resolve("APP-A/MS-001")[1], "PASS")
        self.assertEqual(catalog.resolve("APP-B/MS-001")[1], "PASS")

    def test_unique_bare_ms_is_not_public(self):
        rows = [
            v2_row("APP-A", "APP", "knowledge/application/APP-A/APP-A.md"),
            v2_row("APP-A/MS-ONLY", "MS", "knowledge/application/APP-A/MS-ONLY/MS-ONLY.md",
                   edges=(("implements_to", "APP-A", "关系"),)),
        ]
        catalog = Catalog(rows)
        self.assertEqual(catalog.resolve("MS-ONLY")[1], "UNVERIFIED")
        self.assertEqual(catalog.resolve("APP-A/MS-ONLY")[1], "PASS")

    def test_kind_and_node_key(self):
        self.assertEqual(kind("APP-a/MS-x"), "MS")
        self.assertEqual(kind("BSD-x-L2"), "BSD2")
        self.assertNotEqual(node_key("A-1"), node_key("A-2"))


if __name__ == "__main__":
    unittest.main()
