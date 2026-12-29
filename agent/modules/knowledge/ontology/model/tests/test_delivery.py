"""系统与应用候选通过完整快照校验。"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

from modules.knowledge.ontology.model.tests.test_business import check, row, solution


def entity(rows, local_id):
    return next(item for item in rows if item["local_id"] == local_id)


def system():
    return [
        solution(), row("PL-A", "BS-A"), row("SYS-A", "BS-A"),
        row("PD-A", "SYS-A", line=["PL-A"]), row("FT-A", "PD-A"),
        row("UC-A", "FT-A"), row("BC-A", "SYS-A"),
    ]


class Snapshot(unittest.TestCase):
    def reject(self, rows, *changes):
        for change in changes:
            with self.subTest(change=change), self.assertRaises(ValueError):
                check(*(r for r in rows if r["local_id"] != change["local_id"]), change)


class Delivery(Snapshot):
    def test_product_and_authority(self):
        rows = system() + [
            solution("BS-B"), row("PL-B", "BS-B"), row("BD-A"),
            row("BSD-A", "BS-A", domain=["BD-A"]), row("BSD-B", "BS-B", domain=["BD-A"]),
            row("BSD-C", "BS-A", domain=["BD-A"]), row("BC-B", "SYS-A", maps_to=["BSD-A", "BSD-C"]),
            row("ACT-A", "BS-A"), row("ACT-B", "BS-A"), row("RR-A", "BS-A"),
            row("PM-A", "PD-A"), row("FT-B", "PD-A", module=["PM-A"]),
            row("UC-B", "FT-B", activities=["ACT-A", "ACT-B"]),
            row("SR-A", "PD-A", cases=["UC-A", "UC-B"]), row("SR-B", "PD-A", cases=["UC-B"]),
        ]
        entity(rows, "SYS-A")["attributes"] = dict(permissions=[dict(case="UC-A", role="RR-A")])
        entity(rows, "UC-A")["relations"]["activities"] = ["ACT-A", "ACT-B"]
        index = check(*rows)
        self.assertEqual(index["UC-A"]["authorized_roles"], ["RR-A"])
        self.assertEqual(index["UC-B"]["authorized_roles"], [])
        self.assertEqual(check(*rows, visible=["UC-A", "RR-A"])["UC-A"]["authorized_roles"], [])
        self.assertEqual(len(index["ACT-A"]["incoming"]), 2)
        self.assertIn(("cases", "SR-B"), index["UC-B"]["incoming"])
        self.reject(rows, row("BC-A", "SYS-A", maps_to=["BSD-B"]), row("PD-A", "SYS-A"),
                    row("PD-B", "SYS-A", line=["PL-A"]), row("SYS-B", "BS-A"),
                    row("PD-A", "SYS-A", line=["PL-B"]), row("PD-A", "SYS-A", line=["PL-A", "PL-B"]),
                    row("UC-C"), row("UC-C", "PD-A"), row("UC-C", "FT-A", roles=["RR-A"]),
                    row("SR-C", "FT-A"), row("PM-B", "PD-A", context=["BC-A"]))

    def test_services_and_candidates(self):
        rows = services() + [
            row("MS-B", "APP-A", dict(exemption="监控")), row("AC-B", "APP-A/MS-B"),
            row("AS-B", "APP-A/MS-B", implements_to=["AC-B"]),
            row("AC-C", "APP-A/MS-A", supports=["SC-A"]),
            row("SC-B", "SYS-A"), row("UC-B", "FT-A", uses=["AC-A", "AC-B"]),
        ]
        entity(rows, "AS-A")["relations"]["calls"] = ["APP-A/MS-B/AS-B"]
        entity(rows, "AC-A")["relations"]["supports"] = ["SC-A", "SC-B"]
        entity(rows, "FT-A")["relations"]["supports"] = ["SC-A", "SC-B"]
        entity(rows, "UC-A")["relations"]["uses"] = ["AC-A", "AC-B"]
        index = check(*rows)
        self.assertIn(("supports", "AC-A"), index["SC-B"]["incoming"])
        self.assertNotIn(("uses", "AC-C"), index["UC-A"]["edges"])
        self.assertEqual(index["UC-A"]["authorized_roles"], [])
        self.assertIn(("calls", "APP-A/MS-B/AS-B"), index["APP-A/MS-A/AS-A"]["edges"])
        self.assertNotIn(("implements_to", "AC-B"), index["APP-A/MS-A/AS-A"]["edges"])
        self.reject(rows, row("APP-B", "SYS-A"), row("MS-C", "APP-A"),
                    row("MS-C", "APP-A", dict(exemption="  ")),
                    row("MS-C", "APP-A", dict(exemption="监控"), context=["BC-A"]),
                    row("MS-C", "APP-A", context=["BC-A", "BC-A"]),
                    row("APP-A", "SYS-A", context=["BC-A"]),
                    row("UC-A", "FT-A", supports=["SC-A"]),
                    row("API-A", "APP-A/MS-A", implements_to=["APP-A/MS-B/AS-B"], maps_to=["UC-A"]),
                    row("API-A", "APP-A/MS-A", implements_to=["AC-A"], maps_to=["UC-A"]),
                    row("API-A", "APP-A/MS-A", maps_to=["FT-A"], implements_to=["APP-A/MS-A/AS-A"]),
                    row("API-A", "APP-A/MS-A", maps_to=["UC-A"]),
                    row("API-A", "APP-A/MS-A", implements_to=["APP-A/MS-A/AS-A"]),
                    row("AS-A", "APP-A/MS-A", implements_to=["AC-B"]),
                    row("AS-A", "APP-A/MS-A"), row("UC-A", "FT-A", uses=["AC-C"]))

    def test_detached_and_foreign(self):
        local = [row("APP-X"), row("MS-X", "APP-X"),
                 row("AS-X", "APP-X/MS-X", dict(evidence="src/order"))]
        self.assertIn("APP-X/MS-X/AS-X", check(*local))
        self.reject(local, row("AS-X", "APP-X/MS-X"), row("AC-X", "APP-X/MS-X"),
                    row("MS-X", "APP-X", context=["BC-A"]))
        rows = services() + local + [row("SYS-B", "BS-A"), row("PD-B", "SYS-B", line=["PL-A"]),
                                    row("BC-B", "SYS-B"), row("SC-B", "SYS-B")]
        check(*rows)
        self.reject(rows, row("MS-A", "APP-A", context=["BC-B"]),
                    row("AC-A", "APP-A/MS-A", supports=["SC-B"]),
                    row("AS-X", "APP-X/MS-X", dict(evidence="src"), implements_to=["AC-A"]),
                    row("SYS-B", "BS-A", dict(permissions=[dict(case="UC-A", role="RR-A")])),
                    row("APP-X", attrs=dict(library="orders")))


def services():
    rows = system() + [
        row("SC-A", "SYS-A"), row("APP-A", "SYS-A", dict(library="orders")),
        row("MS-A", "APP-A", context=["BC-A"]),
        row("AC-A", "APP-A/MS-A", supports=["SC-A"]),
        row("AS-A", "APP-A/MS-A", implements_to=["AC-A"]),
        row("API-A", "APP-A/MS-A", maps_to=["UC-A"], implements_to=["APP-A/MS-A/AS-A"]),
        row("RR-A", "BS-A"),
    ]
    entity(rows, "UC-A")["relations"]["uses"] = ["AC-A"]
    return rows


def domain():
    rows = services() + [
        row("BO-A", "BS-A"), row("DD-A", "SYS-A", objects=["BO-A"]), row("DD-B", "SYS-A"),
        row("AGG-A", "BC-A", object=["BO-A"]), row("AGG-B", "BC-A", object=["BO-A"]),
        row("AB-A", "AGG-A"), row("DE-A", "APP-A", parent=["AGG-A"]),
        row("VO-A", "APP-A", context=["BC-A"]), row("DMS-A", "APP-A", context=["BC-A"],
                                                     aggregates=["AGG-A", "AGG-B"], behaviors=["AB-A"]),
        row("ENT-A", "SYS-A", aggregate=["AGG-A"]),
        row("ENT-B", "SYS-A", dict(exception="独立归档"), aggregate=["AGG-B"], domain=["DD-B"]),
        row("BE-A", "BS-A"), row("BE-B", "BS-A"), row("BP-A", "BS-A", handles=["BE-A", "BE-B"]),
        row("EVT-A", "SYS-A", direct=["BE-A"], partial=["BE-B"]),
        row("EVT-B", "SYS-A", partial=["BE-A"]),
    ]
    entity(rows, "AC-A")["relations"]["behaviors"] = ["AB-A"]
    return rows


class Responsibility(Snapshot):
    def test_objects_and_domains(self):
        rows = domain()
        index = check(*rows)
        self.assertIn(("domain", "DD-A"), index["ENT-A"]["edges"])
        self.assertIn(("domain", "ENT-A"), index["DD-A"]["incoming"])
        self.assertNotIn(("domain", "DD-A"), index["ENT-B"]["edges"])
        self.assertIn(("partial", "EVT-B"), index["BE-A"]["incoming"])
        self.assertIn(("behaviors", "AB-A"), index["AC-A"]["edges"])
        hidden = check(*rows, visible=["ENT-A", "DD-A"])
        self.assertEqual(hidden["ENT-A"]["edges"], [])
        self.reject(rows, row("AGG-C", "BC-A"), row("AB-B"), row("UC-A", "FT-A", behaviors=["AB-A"]),
                    row("DE-B", "APP-A"), row("DE-B", "APP-A", parent=["AGG-A", "AGG-B"]),
                    row("VO-B", "APP-A"), row("DMS-B", "APP-A"), row("ENT-C", "SYS-A"),
                    row("ENT-C", "SYS-A", aggregate=["AGG-A", "AGG-B"]),
                    row("ENT-C", "SYS-A", aggregate=["AGG-A"], domain=["DD-B"]),
                    row("DD-A", "SYS-A"), row("DD-C", "SYS-A", objects=["BO-A"]),
                    row("EVT-C", "SYS-A", direct=["BE-A"], partial=["BE-A"]))

    def test_wide_table_and_bindings(self):
        rows = domain() + [
            row("DB-A", "SYS-A"), row("DB-B", "SYS-A"),
            row("DS-A", "APP-A", dict(subtype="TBL", shards=["orders0", "orders1"]),
                store_ref=["DB-A"], carries=["ENT-A", "ENT-B"]),
            row("DS-T", "APP-A", dict(reason="纯技术缓存")),
            row("MW-A", "APP-A", dict(platform="cluster"), stores=["DB-A", "DB-B"]),
            row("MW-B", "APP-A", dict(platform="backup"), stores=["DB-A"]),
            row("CMP-A", "APP-A", bindings=["MW-A", "MW-B"]),
        ]
        entity(rows, "AS-A")["relations"].update(reads=["DS-A"], writes=["DS-T"])
        index = check(*rows)
        self.assertEqual({r for v, r in index["DB-A"]["edges"] if v == "carries"}, {"ENT-A", "ENT-B"})
        self.assertIn(("carries", "DB-A"), index["ENT-A"]["incoming"])
        self.assertNotIn(("reads", "ENT-A"), index["APP-A/MS-A/AS-A"]["edges"])
        self.assertEqual(check(*rows, visible=["DB-A", "ENT-A"])["DB-A"]["edges"], [])
        self.reject(rows, row("DS-B", "APP-A"), row("TBL-X", "APP-A"),
                    row("DS-B", "APP-A", store_ref=["DB-A", "DB-B"], carries=["ENT-A"]),
                    row("DS-B", "APP-A", dict(shards=["orders1"]), store_ref=["DB-A"], carries=["ENT-A"]),
                    row("DB-A", "SYS-A", carries=["ENT-A"]), row("DB-B", "SYS-A", bindings=["MW-A"]),
                    row("AS-A", "APP-A/MS-A", implements_to=["AC-A"], reads=["DS-A/amount"]),
                    row("DS-B", "APP-A", dict(fields=["amount"]), carries=["ENT-A"]),
                    row("MW-C", "APP-A"), row("CMP-B", bindings=["MW-A"]))

    def test_hidden_override_does_not_restore_default(self):
        index = check(*domain(), visible=["BO-A", "DD-A", "AGG-B", "ENT-B"])
        self.assertNotIn(("domain", "DD-A"), index["ENT-B"]["edges"])

    def test_foreign_domains_and_contexts(self):
        rows = domain() + [row("SYS-B", "BS-A"), row("PD-B", "SYS-B", line=["PL-A"]),
                           row("BC-B", "SYS-A"), row("BC-C", "SYS-B"),
                           row("APP-B", "SYS-A"), row("MS-B", "APP-B", context=["BC-B"]),
                           row("DB-X", "SYS-B"), row("DS-X", "APP-B", carries=["ENT-A"])]
        check(*rows)
        self.reject(rows, row("DD-A", "SYS-B", objects=["BO-A"]),
                    row("DE-X", "APP-B", parent=["AGG-A"]),
                    row("VO-X", "APP-B", context=["BC-A"]),
                    row("DMS-X", "APP-B", context=["BC-B"], behaviors=["AB-A"]),
                    row("MS-A", "APP-A", context=["BC-A", "BC-B"]),
                    row("AS-A", "APP-A/MS-A", implements_to=["AC-A"], reads=["DS-X"]),
                    row("ENT-X", "SYS-B", aggregate=["AGG-A"]),
                    row("DS-Y", "APP-A", carries=["ENT-A"], store_ref=["DB-X"]))

    def test_monolith_cli(self):
        rows = domain() + [
            row("PM-A", "PD-A"), row("SR-A", "PD-A"),
            row("DB-A", "SYS-A"), row("DS-A", "APP-A", carries=["ENT-A"], store_ref=["DB-A"]),
            row("MW-A", "APP-A", dict(platform="pool")), row("CMP-A", "APP-A"),
        ]
        script = Path(__file__).resolve().parents[2] / "cli/scripts/knowledge_ontology.py"
        result = subprocess.run([sys.executable, "-B", str(script), "schema", "definitions"],
                                input=json.dumps(dict(model="definitions-1", validation="full", definitions=rows)),
                                text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        index = json.loads(result.stdout)
        for layer, count in [("system", 17), ("application", 8)]:
            self.assertEqual(len({v["type"] for v in index.values() if v["layer"] == layer}), count)
        self.assertIn(["carries", "ENT-A"], index["DB-A"]["edges"])

    def test_identity_keeps_empty_relationships(self):
        from modules.knowledge.ontology.model.src.definitions import preview

        rows = [row("APP-A"), row("MS-A", "APP-A"), row("AGG-A"),
                row("API-A", "APP-A/MS-A", implements_to=[])]
        snapshot = dict(model="definitions-1", definitions=rows)
        self.assertIn("APP-A/MS-A/API-A", preview(snapshot))
        with self.assertRaises(ValueError):
            preview(dict(snapshot, validation="full"))

    def test_call_requires_same_system_or_local_app(self):
        rows = services() + [
            row("APP-X"), row("MS-X", "APP-X"), row("AS-X", "APP-X/MS-X", dict(evidence="src")),
            row("APP-B", "SYS-A"), row("MS-B", "APP-B", context=["BC-A"]),
            row("AC-B", "APP-B/MS-B"), row("AS-B", "APP-B/MS-B", implements_to=["AC-B"]),
        ]
        entity(rows, "AS-A")["relations"]["calls"] = ["APP-B/MS-B/AS-B"]
        self.assertIn(("calls", "APP-B/MS-B/AS-B"), check(*rows)["APP-A/MS-A/AS-A"]["edges"])
        self.reject(rows, row("AS-A", "APP-A/MS-A", implements_to=["AC-A"], calls=["APP-X/MS-X/AS-X"]),
                    row("AS-X", "APP-X/MS-X", dict(evidence="src"), calls=["APP-A/MS-A/AS-A"]))
