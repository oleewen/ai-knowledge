"""Public Profile v2 and identity contracts across the four libraries."""
import json
import unittest

from modules.knowledge.instance.document.identity_paths import expected_relpath, resolve_entity_identity
from modules.knowledge.instance.identity import MODEL_PATH, Catalog, identity
from modules.knowledge.ontology.model.profile import parse_ontology_profile
from modules.sdx.shared import ID_FORMATS


LAYERS = {
    "enterprise": "VC VS BD BSD EC BU BS BI TC",
    "business": "DC SCN BP ACT RR BO BR BE PL",
    "system": "BC AGG AB EVT PD PM FT UC SR SYS SC APP MS AC DD DS ENT",
    "application": "DE VO DMS AS API TBL PDS MW CMP",
}
TYPES = {item["hierarchy"]: item["type"]
         for item in json.loads(MODEL_PATH.read_text())["classes"]["types"]}


def profile(code, eid, name=None):
    fields = {
        "VS": {"end_to_end_owner": "交易组"},
        "RR": {"authority": "退款", "operation_scope": "退款", "data_scope": "本人订单"},
        "BO": {"main_definition_bs": "BS-A"},
    }
    return parse_ontology_profile({"ontology": {
        **fields.get(code, {}), "model_version": "v2", "id": eid, "type": name or TYPES[code.split("-")[0]], "hierarchy": code,
        "title": "退款", "description": "退回货款", "timestamp": "2026-01-01T00:00:00Z",
    }})


class CatalogTests(unittest.TestCase):
    def test_long_term_types_and_stage_requirement(self):
        self.assertEqual(set(TYPES), set(" ".join(LAYERS.values()).split()))
        self.assertTrue(ID_FORMATS["FR"].fullmatch("FR-001"))
        with self.assertRaises(ValueError):
            profile("FR", "FR-001", "Functional Requirement")
        with self.assertRaises(ValueError):
            profile("SYS", "SYS-A", "Application Service")

    def test_every_layer_round_trips_and_rejects_wrong_layer(self):
        parents = {
            "BSD": "BD-A", "EC": "BD-A", "BC": "BD-A/BSD-A",
            "AGG": "BD-A/BSD-A/BC-A", "AB": "BD-A/BSD-A/BC-A/AGG-A",
            "EVT": "BC-A", "PM": "PD-A", "APP": "SYS-A", "MS": "SYS-A/APP-A",
            "AC": "APP-A/MS-A", "DS": "DD-A", "ENT": "DD-A/DS-A",
            "TBL": "ENT-A", "PDS": "ENT-A", "CMP": "MW-A",
        }
        for layer, codes in LAYERS.items():
            for code in codes.split():
                with self.subTest(code=code):
                    host = {"MS": "APP-A/", "AS": "APP-A/MS-A/", "API": "APP-A/MS-A/"}
                    p = profile("BSD-L1" if code == "BSD" else code, host.get(code, "") + code + "-A")
                    path = expected_relpath(p, layer, parents.get(code))
                    self.assertEqual(resolve_entity_identity(p, layer, path).status, "PASS")
                    for wrong in set(LAYERS) - {layer}:
                        with self.assertRaises(ValueError):
                            expected_relpath(p, wrong, parents.get(code))
        subdomain = profile("BSD-L2", "BSD-A-L2")
        self.assertEqual(expected_relpath(subdomain, "enterprise", "BD-A").name, "BSD-A-L2.md")

    def test_scoped_services_and_entry_reassignment(self):
        def row(eid, *targets):
            code = eid.split("/")[-1].split("-")[0]
            return {"profile": profile(code, eid), "path": eid,
                    "edges": [("implements_to", target, "关系") for target in targets]}

        hosts = ["APP-A/MS-X", "APP-A/MS-Y", "APP-B/MS-X"]
        rows = [row("APP-A"), row("APP-B")]
        for ms in hosts:
            rows.append(row(ms, ms.split("/")[0]))
            for code in ("AS", "API"):
                with self.assertRaises(ValueError):
                    profile(code, code + "-1")
                rows.append(row(identity(code + "-1", ms), ms))
                self.assertTrue(rows[-1]["profile"].scoped)
        ms = hosts[0]
        rows.append(row(ms + "/AS-2", ms))
        for first, second in [("AS-1", "AS-2"), ("AS-2", "AS-1")]:
            entries = [row(ms + "/API-1", ms, ms + "/" + first),
                       row(ms + "/API-2", ms, ms + "/" + second)]
            current = [r for r in rows if r["path"] != ms + "/API-1"] + entries
            catalog = Catalog(current)
            for item in current:
                self.assertEqual(catalog.resolve(item["path"])[1], "PASS", item["path"])
            for code in ("AS", "API"):
                self.assertNotEqual(catalog.resolve(code + "-2")[1], "PASS")
                eid = ms + "/" + code + "-1"
                duplicate = Catalog(current + [row(eid, ms)])
                self.assertEqual(duplicate.resolve(eid)[1], "AMBIGUOUS")
        bad = row(ms + "/AS-3", hosts[1])
        self.assertEqual(Catalog(rows + [bad]).resolve(bad["path"])[1], "FAIL")

    def test_governance_targets_survive_reordering_and_display_renames(self):
        from modules.knowledge.instance.identity import ClauseRef, ClauseIndex, IdentityError

        target = ClauseRef("sales", "BR-refund", "limit")
        other = ClauseRef("support", "BR-refund", "limit")
        host = ClauseRef("sales", "BR-refund")
        ledger = {"GAP-1": [target], "ASSESSMENT-1": [host], "ADR-1": [other]}
        index = ClauseIndex()
        index.register(host, [("limit", "退款期限"), ("amount", "金额")])
        index.register(ClauseRef("support", "BR-refund"), [("limit", "响应期限")])
        index.register(host, [("amount", "金额"), ("limit", "退款时限")])
        self.assertEqual(index.resolve(target), "退款时限")
        self.assertEqual(index.resolve(other), "响应期限")
        self.assertEqual(index.references(other, ledger), {"ADR-1"})
        self.assertEqual(index.references(target, ledger), {"GAP-1"})
        self.assertEqual(index.references(host, ledger), {"ASSESSMENT-1", "GAP-1"})
        with self.assertRaises(IdentityError):
            index.register(host, [("limit", "A"), ("limit", "B")])
        self.assertEqual(index.resolve(target), "退款时限")
        index.register(host, [("deadline", "退款时限")])
        with self.assertRaises(IdentityError):
            index.resolve(target)
        with self.assertRaises(IdentityError):
            index.register(host, [("limit", "新条款")])
        with self.assertRaises(IdentityError):
            index.register(ClauseRef("app", "AS-1"), [])

    def test_wrong_layer_or_conflicting_host_cannot_locate_a_service(self):
        service = profile("AS", "APP-A/MS-X/AS-1")
        path = expected_relpath(service, "application")
        self.assertEqual(resolve_entity_identity(service, "system", path).status, "FAIL")
        with self.assertRaises(ValueError):
            expected_relpath(service, "application", "APP-A/MS-Y")
