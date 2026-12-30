"""04 通过主定义预览验证目标模型的授权和能力关系。"""
import json
from pathlib import Path
import subprocess
import sys
import unittest

from modules.knowledge.ontology.model.src.definitions import preview
from modules.knowledge.ontology.model.tests.test_business import row, solution


def check(*rows, **options):
    return preview(dict(model="definitions-2", validation="full", definitions=list(rows), **options))


def authorized(key, *domains, **attrs):
    return dict(solution(key, **attrs), relations=dict(authorized_domains=list(domains)))


class Domains(unittest.TestCase):
    def test_same_name_in_independent_solutions(self):
        graph = check(
            row("BD-ORDER"), row("BD-SHIP"),
            authorized("BS-TRADE", "BD-ORDER", boundary="订单确认"),
            authorized("BS-FULFILL", "BD-SHIP", boundary="发货确认"),
            row("BSD-ORDER", "BS-TRADE", dict(name="确认"), domain=["BD-ORDER"]),
            row("BSD-SHIP", "BS-FULFILL", dict(name="确认"), domain=["BD-SHIP"]),
        )
        self.assertIn(("belongs_to", "BSD-ORDER"), graph["BS-TRADE"]["incoming"])
        self.assertIn(("belongs_to", "BSD-SHIP"), graph["BS-FULFILL"]["incoming"])

    def test_root_outside_granted_subtree_fails(self):
        for domain in ("BD-PARENT", "BD-OTHER"):
            with self.subTest(domain=domain), self.assertRaisesRegex(ValueError, "BSD-X.*授权"):
                check(authorized("BS-A", "BD-A"), row("BD-A", parent=["BD-PARENT"]),
                      row("BD-PARENT"), row("BD-OTHER"), row("BSD-X", "BS-A", domain=[domain]))

    def test_missing_and_hidden_grants_remain_unverified(self):
        domains = [row("BD-X"), row("BSD-X", "BS-A", domain=["BD-X"])]
        for bs in (solution(), authorized("BS-A")):
            graph = check(bs, *domains)
            self.assertEqual("UNVERIFIED", graph["BSD-X"]["authorization"])
        graph = check(authorized("BS-A", "BD-X"), *domains, visible=["BS-A", "BSD-X"])
        self.assertEqual("UNVERIFIED", graph["BSD-X"]["authorization"])
        self.assertNotIn("BD-X", str(graph))

    def test_children_inherit_the_root_domain_and_its_authorization(self):
        rows = [authorized("BS-A", "BD-TOP"), row("BD-TOP"), row("BD-MID", parent=["BD-TOP"]),
                row("BD-X", parent=["BD-MID"]), row("BSD-X", "BS-A", domain=["BD-X"]),
                row("BSD-Y", "BS-A", parent=["BSD-X"]), row("BSD-Z", "BS-A", parent=["BSD-Y"])]
        graph = check(*reversed(rows))
        self.assertEqual("PASS", graph["BSD-Z"]["authorization"])
        self.assertIn(("domain", "BD-X"), graph["BSD-Z"]["edges"])
        self.assertIn(("domain", "BSD-Z"), graph["BD-X"]["incoming"])
        partial = check(*rows, visible=["BS-A", "BD-X", "BD-TOP", "BSD-X", "BSD-Z"])
        self.assertEqual("UNVERIFIED", partial["BSD-X"]["authorization"])
        self.assertNotIn(("domain", "BD-X"), partial["BSD-Z"]["edges"])
        for links in (dict(parent=["BSD-X", "BSD-Y"]), dict(parent=["BSD-Y"], domain=["BD-X"]),
                      dict(domain=["BD-X", "BD-MID"]), {}):
            with self.subTest(links=links), self.assertRaises(ValueError):
                check(*rows, row("BSD-BAD", "BS-A", **links))

    def test_primary_result_is_unique_across_capabilities(self):
        rows = [row("EC-X"), row("EC-Y"), row("VS-A", attrs=dict(stages=[dict(local_id="VSS-A")]))]
        allocation = dict(capability="EC-X", role="primary", scope="境内", stage="VS-A/VSS-A",
                          organization="组织", customer="顾客", requirements="按期交付", result="签收")
        rows.append(solution(allocations=[allocation]))
        for patch in (dict(role="collaborator"), dict(scope="境外"), dict(result="揽收")):
            check(*rows, solution("BS-B", allocations=[allocation | patch]))
        with self.assertRaisesRegex(ValueError, "主责冲突"):
            check(*rows, solution("BS-B", allocations=[allocation | dict(capability="EC-Y")]))

    def test_target_disallows_ec_consumption(self):
        allocation = dict(capability="EC-A", role="consumer", scope="订单", organization="甲",
                          customer="顾客", requirements="交付")
        proof = dict(capability="EC-A", evidence="记录")
        for bad in (solution(allocations=[allocation]), row("BP-A", "BS-B", dict(usage=[proof])),
                    row("ACT-A", "BS-B", dict(usage=[proof]))):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check(row("EC-A"), solution("BS-B"), bad)

    def test_open_dependency_does_not_transfer_support_or_responsibility(self):
        allocation = dict(capability="EC-SHIP", role="primary", scope="物流", organization="甲",
                          customer="顾客", requirements="交付")
        graph = check(solution("BS-TRADE"), solution("BS-FULFILL", allocations=[allocation]),
                      row("EC-SHIP"), row("EC-TRACK"),
                      row("DC-QUERY", "BS-TRADE", uses=["DC-SHIP"]),
                      row("DC-SHIP", "BS-FULFILL", open_to=["BS-TRADE"], supports=["EC-SHIP", "EC-TRACK"]))
        self.assertCountEqual([("belongs_to", "BS-TRADE"), ("uses", "DC-SHIP")],
                              graph["DC-QUERY"]["edges"])
        self.assertEqual([], graph["BS-TRADE"]["edges"])
        self.assertNotIn("actual_use", graph["BS-TRADE"])
        self.assertIn(("primary", "EC-SHIP"), graph["BS-FULFILL"]["edges"])
        for key in ("EC-SHIP", "EC-TRACK"):
            self.assertIn(("supports", "DC-SHIP"), graph[key]["incoming"])
            self.assertNotIn(("supports", "DC-QUERY"), graph[key]["incoming"])

    def test_remote_dependency_requires_a_grant_on_that_capability(self):
        for grants in ([], ["BS-C"]):
            with self.subTest(grants=grants), self.assertRaisesRegex(ValueError, "DC-Y.*开放"):
                check(solution(), solution("BS-B"), solution("BS-C"),
                      row("DC-X", "BS-A", uses=["DC-Y"]),
                      row("DC-P", "BS-B", open_to=["BS-A"]),
                      row("DC-Y", "BS-B", parent=["DC-P"], open_to=grants),
                      row("DC-Z", "BS-B", parent=["DC-Y"], open_to=["BS-A"]))

    def test_static_cycle_warns_only_on_visible_cycle_members(self):
        rows = [solution(), row("DC-A", "BS-A", uses=["DC-B"]),
                row("DC-B", "BS-A", uses=["DC-C", "DC-D"]),
                row("DC-C", "BS-A", uses=["DC-A"]), row("DC-D", "BS-A"),
                row("DC-E", "BS-A", uses=["DC-B"]), row("DC-F", "BS-A", uses=["DC-F"])]
        graph = check(*rows)
        for key in ("DC-A", "DC-B", "DC-C", "DC-F"):
            self.assertIn("依赖环", " ".join(graph[key]["warnings"]))
        for key in ("DC-D", "DC-E"):
            self.assertFalse(graph[key].get("warnings"))
        partial = check(*rows, visible=["BS-A", "DC-A", "DC-B"])
        self.assertFalse(partial["DC-A"].get("warnings"))
        with self.assertRaisesRegex(ValueError, "分解环"):
            check(solution(), row("DC-X", "BS-A", parent=["DC-X"]))

    def test_activity_primary_is_local_and_auxiliaries_require_access(self):
        rows = [solution(), solution("BS-B"), row("DC-A", "BS-A"), row("DC-B", "BS-A"),
                row("DC-OPEN", "BS-B", open_to=["BS-A"]), row("DC-CLOSED", "BS-B")]
        graph = check(*rows, row("ACT-X", "BS-A", auxiliary_domains=["DC-B", "DC-OPEN"]))
        self.assertIn(("auxiliary_domains", "ACT-X"), graph["DC-OPEN"]["incoming"])
        self.assertFalse(graph["ACT-X"].get("warnings"))
        for primary, auxiliary in [(["DC-A", "DC-B"], []), (["DC-OPEN"], []),
                                   ([], ["DC-CLOSED"]), (["DC-A"], ["DC-A"]),
                                   (["DC-A"], ["DC-B", "DC-B"])]:
            with self.subTest(primary=primary, auxiliary=auxiliary), self.assertRaises(ValueError):
                check(*rows, row("ACT-X", "BS-A", primary_domain=primary, auxiliary_domains=auxiliary))

    def test_auxiliary_mismatches_warn_both_ways_without_adding_edges(self):
        rows = [solution(), row("DC-A", "BS-A", uses=["DC-B"]),
                row("DC-B", "BS-A"), row("DC-C", "BS-A"),
                row("ACT-X", "BS-A", primary_domain=["DC-A"], auxiliary_domains=["DC-C"]),
                row("ACT-Y", "BS-A", primary_domain=["DC-A"], auxiliary_domains=["DC-B"])]
        graph = check(*rows)
        self.assertFalse(graph["ACT-Y"].get("warnings"))
        self.assertIn("DC-B", str(graph["ACT-X"]["warnings"]))
        self.assertIn("DC-C", str(graph["ACT-X"]["warnings"]))
        self.assertNotIn(("uses", "DC-C"), graph["DC-A"]["edges"])
        self.assertNotIn(("auxiliary_domains", "DC-B"), graph["ACT-X"]["edges"])
        partial = check(*rows, visible=["ACT-X", "DC-A", "DC-B"])
        self.assertNotIn("DC-C", str(partial))

    def test_capability_domains_distinguish_unassigned_from_unknown_without_inheritance(self):
        rows = [authorized("BS-A", "BD-X"), row("BD-X"), row("BSD-X", "BS-A", domain=["BD-X"]),
                row("DC-X", "BS-A", domain=["BSD-X"]), row("DC-Y", "BS-A", parent=["DC-X"]),
                row("DC-Z", "BS-A", parent=["DC-X"], domain=[]), row("EC-X", domain=["BD-X"]),
                row("EC-Y", parent=["EC-X"]), row("EC-Z", parent=["EC-X"], domain=[])]
        graph = check(*rows)
        for kind in ("DC", "EC"):
            self.assertEqual("UNVERIFIED", graph[kind+"-Y"]["domain_status"])
            self.assertEqual("UNASSIGNED", graph[kind+"-Z"]["domain_status"])
            for suffix in ("-Y", "-Z"):
                self.assertNotIn("domain", dict(graph[kind+suffix]["edges"]))
        partial = check(*rows, visible=["DC-X", "EC-X"])
        for key in partial:
            self.assertEqual("UNVERIFIED", partial[key]["domain_status"])


class UnifiedDomainValidation(unittest.TestCase):
    def validate(self, *rows, as_json=True, model="definitions-2", **options):
        cli = Path(__file__).resolve().parents[3] / "instance/cli/scripts/validate_knowledge.py"
        args = [sys.executable, "-B", str(cli), "--definitions"]
        if as_json:
            args.append("--json")
        snapshot = dict(model=model, validation="full", definitions=list(rows), **options)
        result = subprocess.run(args, input=json.dumps(snapshot), text=True, capture_output=True)
        self.assertEqual("", result.stderr)
        return result.returncode, json.loads(result.stdout) if as_json else result.stdout

    def test_missing_authorization_is_incomplete_without_failure(self):
        rows = [solution(), row("BD-X"), row("BSD-X", "BS-A", domain=["BD-X"])]
        code, report = self.validate(*rows)
        self.assertEqual(2, code)
        self.assertEqual("INCOMPLETE", report["status"])
        self.assertEqual(1, report["summary"]["UNVERIFIED"])
        self.assertEqual(0, report["summary"]["FAIL"])
        issues = [item for item in report["checks"] if item["status"] == "UNVERIFIED"]
        self.assertEqual(["BSD-X"], [item["object"] for item in issues])
        self.assertIn("授权", issues[0]["evidence"])
        self.assertEqual(0, self.validate(*rows, model="definitions-1")[0])
        self.assertEqual(0, self.validate(authorized("BS-A", "BD-X"), *rows[1:])[0])
        self.assertEqual(1, self.validate(authorized("BS-A", "BD-Y"), row("BD-Y"), *rows[1:])[0])

    def test_dependency_cycle_warns_in_json_and_text_without_blocking(self):
        rows = [solution(), row("DC-B", "BS-A", uses=["DC-A"]), row("DC-A", "BS-A", uses=["DC-B"])]
        code, report = self.validate(*rows)
        self.assertEqual(0, code)
        self.assertEqual("PASS", report["status"])
        self.assertEqual(["DC-A", "DC-B"], [item["object"] for item in report["warnings"]])
        self.assertIn("静态依赖环", report["warnings"][0]["evidence"])
        code, text = self.validate(*rows, as_json=False)
        self.assertEqual(0, code)
        self.assertIn("[WARNING]", text)
        self.assertIn("静态依赖环", text)
        _, partial = self.validate(*rows, visible=["BS-A", "DC-A"])
        self.assertNotIn("warnings", partial)
        self.assertNotIn("DC-B", json.dumps(partial))
