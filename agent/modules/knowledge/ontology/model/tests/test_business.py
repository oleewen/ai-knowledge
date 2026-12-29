"""04 企业与业务候选只通过公开入口验收。"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

from modules.knowledge.ontology.model.src.definitions import preview


def row(key, host=None, attrs=None, **relations):
    result = dict(type=key.split("-")[0], local_id=key, relations=relations)
    if host:
        result["host"] = host
    if attrs is not None:
        result["attributes"] = attrs
    return result


def solution(key="BS-A", **attrs):
    facts = dict(owner="组织", goal="交付", boundary="订单", enterprise_parent="集团")
    return row(key, attrs=facts | attrs)


def check(*rows, **options):
    return preview(dict(model="definitions-1", validation="full", definitions=list(rows), **options))


class Business(unittest.TestCase):
    def test_full_and_identity_cli(self):
        snapshot = dict(model="definitions-1", definitions=[row("BS-A")])
        self.assertIn("BS-A", preview(snapshot))
        self.assertIn("PL-X", check(solution(), row("PL-X", "BS-A")))
        for field in solution()["attributes"]:
            incomplete = solution()
            del incomplete["attributes"][field]
            with self.assertRaisesRegex(ValueError, field):
                check(incomplete)
        with self.assertRaisesRegex(ValueError, "owner"):
            preview(dict(snapshot, definitions=[solution(), row("BS-B")]))
        with self.assertRaisesRegex(ValueError, "逻辑库"):
            check(solution(library="L"), solution("BS-B", library="L"))
        script = Path(__file__).resolve().parents[2] / "cli/scripts/validate.py"
        for rows, expected in [([solution()], 0), ([row("BS-A")], 1)]:
            result = subprocess.run([sys.executable, "-B", str(script), "definitions"],
                                    input=json.dumps(dict(snapshot, definitions=rows, validation="full")),
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, expected, result.stderr)
            if expected:
                self.assertIn("owner", result.stderr)

    def test_forests_and_responsibility(self):
        rows = [solution(), solution("BS-B"), row("BD-X"), row("BD-Y", parent=["BD-X"]),
                row("BD-Z", parent=["BD-Y"]), row("BSD-X", "BS-A", domain=["BD-X"]),
                row("BSD-Y", "BS-A", domain=["BD-Z"]), row("EC-X", domain=["BD-X"]),
                row("EC-Y", parent=["EC-X"], domain=["BD-Z"]), row("EC-U")]
        parent = "BSD-X"
        for i in range(4):
            rows.append(row(f"BSD-{i}", "BS-A", parent=[parent]))
            parent = f"BSD-{i}"
        rows += [row("DC-X", "BS-A", domain=["BSD-X"], supports=["EC-X", "EC-Y"]),
                 row("DC-Y", "BS-A", domain=[parent], parent=["DC-X"], supports=["EC-X", "EC-Y"])]
        self.assertIn(("supports", "DC-Y"), check(*rows)["EC-Y"]["incoming"])
        for bad in [row("BSD-A", "BS-A"), row("BSD-A", "BS-B", parent=["BSD-X"]),
                    row("BSD-A", "BS-A", parent=["BSD-X"], domain=["BD-X"]),
                    row("DC-A", "BS-A", parent=["DC-Y"], domain=["BSD-Y"]),
                    row("EC-A", parent=["EC-Y"], domain=["BD-X"])]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check(*rows, bad)
        for kind in ("EC", "DC", "BD", "BSD"):
            host = "BS-A" if kind in ("DC", "BSD") else None
            with self.assertRaisesRegex(ValueError, "环"):
                check(solution(), row(kind+"-A", host, parent=[kind+"-B"]),
                      row(kind+"-B", host, parent=[kind+"-A"]))

    def test_stage_scope_roles_and_consumption(self):
        stage = dict(local_id="VSS-X", requires=["EC-A"])
        allocation = dict(capability="EC-A", role="primary", scope="境内", stage="VS-A/VSS-X",
                          organization="组织", team="交付组", customer="顾客", requirements="签收")
        rows = [row("VS-B"), row("VS-A", attrs=dict(stages=[stage]), chain=["VC-A"]),
                row("VC-A"), row("EC-A"), row("BD-A"), row("BU-A", attrs=dict(independent=True)),
                dict(solution(allocations=[allocation]), relations=dict(
                    authorized_domains=["BD-A"], participants=["BU-A"]))]
        for patch in [dict(role="collaborator"), dict(role="consumer"), dict(scope="境外")]:
            result = check(*rows, solution("BS-B", allocations=[allocation | patch]))
            self.assertIn(("capability", "EC-A"), result["BS-B"]["edges"])
        for bad in [solution("BS-B", allocations=[allocation]),
                    solution("BS-B", allocations=[allocation | dict(role="uses")]),
                    solution("BS-B", allocations=[allocation | dict(stage="VS-B/VSS-X")]),
                    row("BD-B", chain=["VC-A"]), row("BU-B", attrs=dict(independent=False)),
                    row("TC-A", attrs=dict(purpose="implementation")),
                    row("VS-C", attrs=dict(stages=[stage, stage])),
                    dict(solution("BS-B"), relations=dict(uses=["EC-A"]))]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check(*rows, bad)
        self.assertIn("TC-X", check(row("TC-X", attrs=dict(purpose="standard"))))

    def test_execution_and_cross_solution_objects(self):
        rows = [solution(), solution("BS-B"), row("BO-X", "BS-B"), row("RR-X", "BS-A"),
                row("RR-Y", "BS-A"), row("BR-X", "BS-A"), row("DC-X", "BS-A"),
                row("DC-Y", "BS-A"), row("BE-X", "BS-B"), row("BP-SIMPLE", "BS-A"),
                row("ACT-X", "BS-A", roles=["RR-X", "RR-Y"], objects=["BO-X"],
                    rules=["BR-X"], primary_domain=["DC-X"]),
                row("ACT-Y", "BS-A", roles=["RR-X", "RR-Y"]),
                row("BO-Y", "BS-A", related=["BO-X"])]
        step = dict(local_id="ST-A", activity="ACT-X")
        flow = row("BP-A", "BS-A", dict(steps=[step, dict(local_id="ST-B")]), handles=["BE-X"])
        result = check(*rows, flow)
        self.assertIn(("activity", "ACT-X"), result["BP-A"]["edges"])
        self.assertIn(("objects", "ACT-X"), result["BO-X"]["incoming"])
        self.assertIn("BE-X", check(*rows, row("SCN-X", "BS-A", handles=["BE-X"])))
        with self.assertRaisesRegex(ValueError, "承接"):
            check(*rows)
        for bad in [row("ACT-Z", "BS-A", primary_domain=["DC-X", "DC-Y"]),
                    row("BO-Z", "BS-A", dict(local_extensions=[])), row("PL-X"),
                    row("BP-Z", "BS-A", dict(steps=[step, step])),
                    row("BP-Z", "BS-B", dict(steps=[step])),
                    row("ST-A"), row("EP-A"), row("VSS-A")]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check(*rows, flow, bad)

    def test_extension_identity_and_transmission(self):
        contract = dict(dimensions=["channel", "region"], transmission="shared")
        bi = row("BI-X", attrs=contract, participants=["BS-A", "BS-B"])
        point = dict(local_id="EP-X", inputs="订单", outputs="费用", invariants="非负",
                     identity="BI-X", bindings=["channel", "region"], default="标准",
                     strategy="ordered", matches=["先折扣", "后税费"], source="BS-B")
        def flow(**changes):
            return row("BP-A", "BS-A", dict(extensions=[point | changes]))

        base = [solution(), solution("BS-B")]
        self.assertIn(("identity", "BI-X"), check(*base, bi, flow())["BP-A"]["edges"])
        for patch in [dict(bindings=["region"]), dict(bindings=[]), dict(identity="BI-Y"),
                      dict(strategy="exclusive"), dict(invariants=""), dict(strategy="auto")]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                check(*base, bi, flow(**patch))
        with self.assertRaisesRegex(ValueError, "传递"):
            check(*base, dict(bi, attributes=contract | dict(transmission="local")), flow())
        other = row("BI-Y", attrs=dict(dimensions=["area", "store"], transmission="shared"),
                    participants=["BS-A", "BS-B"])
        with self.assertRaisesRegex(ValueError, "映射"):
            check(*base, bi, other, flow(source_identity="BI-Y"))
        check(*base, bi, other, flow(source_identity="BI-Y", mapping={"area": "region", "store": "channel"}))

    def test_actual_use_requires_visible_evidence(self):
        stage = dict(local_id="VSS-X")
        item = dict(capability="EC-A", role="consumer", scope="境内", stage="VS-A/VSS-X",
                    organization="甲", team="乙", customer="丙", requirements="签收")
        rows = [solution(allocations=[item]), row("EC-A"), row("VS-A", attrs=dict(stages=[stage]))]
        self.assertIsNone(check(*rows)["BS-A"]["actual_use"])
        proof = dict(capability="EC-A", evidence="交付记录")
        flow = row("BP-X", "BS-A", dict(usage=[proof]))
        result = check(*rows, flow)["BS-A"]
        self.assertEqual(result["actual_use"], ["EC-A"])
        self.assertIn(("consumer", "EC-A"), result["edges"])
        self.assertNotIn(("primary", "EC-A"), result["edges"])
        self.assertIsNone(check(*rows, flow, visible=["BS-A", "EC-A"])["BS-A"]["actual_use"])
        with self.assertRaisesRegex(ValueError, "evidence"):
            check(*rows, row("BP-X", "BS-A", dict(usage=[dict(capability="EC-A")])))

    def test_layer_catalog_and_moves(self):
        enterprise = "VC VS BD EC BU BS BI TC".split()
        business = "BSD DC SCN BP ACT RR BO BR BE PL".split()
        rows = [row(kind+"-X") for kind in enterprise + business]
        result = preview(dict(model="definitions-1", definitions=rows))
        for layer, kinds in [("enterprise", enterprise), ("business", business)]:
            self.assertCountEqual([v["type"] for v in result.values() if v["layer"] == layer], kinds)
        old = [solution(), row("ACT-X", "BS-A"),
               row("BP-X", "BS-A", dict(steps=[dict(local_id="ST-X", activity="ACT-X")]))]
        with self.assertRaisesRegex(ValueError, "未同步引用"):
            check(solution(), row("ACT-Y", "BS-A"), row("BP-X", "BS-A"),
                  previous=old, moves={"ACT-X": "ACT-Y"})

    def test_hidden_invalid_fragment_and_no_downgrade(self):
        item = dict(capability="EC-A", role="primary", stage="VS-A/VSS-X", scope="国内",
                    organization="甲", team="乙", customer="丙", requirements="签收")
        with self.assertRaisesRegex(ValueError, "受限"):
            check(solution(allocations=[item]), row("EC-A"), row("VS-A", attrs=[]), visible=[])
        for attrs in [dict(owner=["甲", "乙"]), dict(library=["L", "M"]),
                      dict(enterprise_parent=["集团", "分部"]), dict(boundary=" ")]:
            with self.assertRaises(ValueError):
                check(solution(**attrs))
        with self.assertRaises(ValueError):
            preview(dict(model="definitions-1", definitions=[row("BS-X")], validation="identity"))
        with self.assertRaises(ValueError):
            preview(dict(model="definitions-1", definitions=[row("BS-X", attrs={})]))

    def test_allocation_before_stage_and_team_are_known(self):
        item = dict(capability="EC-A", role="primary", scope="订单", organization="甲",
                    customer="顾客", requirements="交付")
        rows = [row("EC-A"), solution(allocations=[item])]
        self.assertIn(("primary", "EC-A"), check(*rows)["BS-A"]["edges"])
        check(*rows, solution("BS-B", allocations=[item]))
        for patch in [dict(team=" "), dict(stage="VS-A/VSS-X")]:
            with self.assertRaises(ValueError):
                check(row("EC-A"), solution(allocations=[item | patch]))
