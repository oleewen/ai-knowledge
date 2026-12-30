"""08 通过 definitions-2 预览和统一校验核对扩展声明，不验证实际执行。"""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from modules.knowledge.ontology.model.tests.test_business import row, solution
from modules.knowledge.ontology.model.tests.test_domains import check


def flow(key, *positions):
    return row(key, "BS-A", dict(activities=list(positions)))


class Extensions(unittest.TestCase):
    def test_b06_recursive_subprocess_fails_unified_validation(self):
        cli = Path(__file__).resolve().parents[3] / "instance/cli/scripts/validate_knowledge.py"
        child = flow("BP-CHILD", dict(local_id="POS-RETURN", subprocess="BP-MAIN"))
        for target in ("BP-MAIN", "BP-CHILD"):
            main = flow("BP-MAIN", dict(local_id="POS-CALL", subprocess=target))
            snapshot = dict(model="definitions-2", validation="full", definitions=[solution(), main, child])
            result = subprocess.run([sys.executable, "-B", str(cli), "--definitions", "--json"],
                                    input=json.dumps(snapshot), text=True, capture_output=True)
            self.assertEqual(1, result.returncode, result.stdout + result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual("FAIL", report["status"])
            self.assertRegex(report["checks"][0]["evidence"], "BP-MAIN.*递归")

    def test_business_loop_requires_exit_and_cannot_mask_recursion(self):
        loop = dict(local_id="POS-RETRY", control="loop")
        bounded = dict(loop, exit_condition="退款成功或重试已达三次")
        graph = check(solution(), flow("BP-MAIN", bounded))
        self.assertEqual("退款成功或重试已达三次",
                         graph["BP-MAIN"]["positions"]["POS-RETRY"]["exit_condition"])
        for bad in (loop, dict(bounded, control="join")):
            with self.assertRaisesRegex(ValueError, "BP-MAIN.*POS-RETRY"):
                check(solution(), flow("BP-MAIN", bad))
        with self.assertRaisesRegex(ValueError, "递归"):
            check(solution(), flow("BP-MAIN", bounded, dict(local_id="POS-CALL", subprocess="BP-MAIN")))

    def test_b10_point_has_one_owner_and_no_default_or_reverse_declarations(self):
        contract = dict(inputs="订单金额", outputs="折扣", invariants="折扣不超过金额",
                        variation_scope="折扣算法")
        rows = [solution(), row("DC-A", "BS-A"), row("DC-B", "BS-A"), row("EP-B", "DC-B")]
        point = row("EP-A", "DC-A", contract)
        implementation = row("EI-A", "BS-A", implements=["EP-A"])
        graph = check(*rows, point, implementation)
        self.assertEqual([("belongs_to", "DC-A")], graph["EP-A"]["edges"])
        for bad in (row("EP-A"), row("EP-A", "BS-A"), row("EP-A", ["DC-A", "DC-B"]),
                    row("EP-A", "DC-A", dict(contract, default="EI-A")),
                    row("EP-A", "DC-A", dict(inputs="金额")),
                    row("EP-A", "DC-A", target=["BP-A"])):
            with self.subTest(point=bad), self.assertRaisesRegex(ValueError, "EP-A"):
                check(*rows, bad, implementation)
        with self.assertRaisesRegex(ValueError, "重复 EP-A"):
            check(*rows, point, row("EP-A", "DC-B"))
        for bad in (row("EI-A", "BS-A"), row("EI-A", "BS-A", implements=["EP-A", "EP-B"]),
                    row("EI-A", "BS-A", dict(overrides="ACT-A"), implements=["EP-A"]),
                    row("EI-A", "BS-A", implements=["EP-A"], integrated_by=["BS-A"])):
            with self.subTest(implementation=bad), self.assertRaisesRegex(ValueError, "EI-A"):
                check(*rows, point, bad)

    def test_b11_unique_target_is_a_position_even_within_one_entity(self):
        rows = [solution(), row("DC-A", "BS-A"), row("EP-A", "DC-A")]
        first = dict(local_id="POS-FIRST", extension_point="EP-A")
        second = dict(first, local_id="POS-SECOND")
        for key in ("BP-A", "ACT-A", "BR-A"):
            def host(*positions):
                if key == "BP-A":
                    return flow(key, *positions)
                return row(key, "BS-A", dict(extension_positions=list(positions)))

            with self.subTest(target=key):
                graph = check(*rows, host(first))
                self.assertEqual([("extension_point", key)], graph["EP-A"]["incoming"])
                self.assertEqual(dict(entity=key, position="POS-FIRST"), graph["EP-A"]["target"])
                self.assertNotIn("target", check(*rows, host(first), visible=["EP-A"])["EP-A"])
                with self.assertRaisesRegex(ValueError, "EP-A.*多个扩展目标"):
                    check(*rows, host(first, second))
                with self.assertRaisesRegex(ValueError, "EP-A.*多个扩展目标"):
                    check(*rows, host(first), flow("BP-OTHER", first))

    def test_b12_only_current_solution_can_offer_integrated_authorized_candidates(self):
        position = dict(local_id="POS-PRICE", extension_point="EP-PRICE")
        base = [solution("BS-PROVIDER"), row("DC-PRICE", "BS-A"), row("EP-PRICE", "DC-PRICE"),
                flow("BP-BUY", position),
                row("EI-STORE", "BS-PROVIDER", implements=["EP-PRICE"]),
                row("EI-WEB", "BS-A", implements=["EP-PRICE"])]
        original = deepcopy(base)
        for key in ("BS-A", "BS-PROVIDER"):
            self.assertEqual([], check(solution(), *base)[key]["selectable_implementations"])
        store = dict(implementation="EI-STORE", condition="门店下单", authorized=True)
        web = dict(implementation="EI-WEB", condition="线上下单", authorized=False)
        current = solution(integrations=[store, web])
        graph = check(*reversed(base), current)
        self.assertEqual([store], graph["BS-A"]["selectable_implementations"])
        self.assertCountEqual([("integrates", "EI-STORE"), ("integrates", "EI-WEB")],
                              graph["BS-A"]["edges"])
        self.assertEqual([], graph["BS-PROVIDER"]["selectable_implementations"])
        self.assertEqual(original, base)
        for hidden in ("EP-PRICE", "DC-PRICE", "EI-STORE", "BP-BUY", "BS-PROVIDER"):
            partial = check(current, *base, visible=list(graph.keys() - {hidden}))
            self.assertEqual([], partial["BS-A"]["selectable_implementations"])
            self.assertNotIn(hidden, str(partial))
        for bad in (dict(store, condition=""), dict(store, authorized="yes"),
                    dict(implementation="EI-STORE", condition="门店下单"),
                    dict(implementation="EI-STORE", authorized=True)):
            with self.subTest(integration=bad), self.assertRaisesRegex(ValueError, "BS-A"):
                check(solution(integrations=[bad]), *base)

    def test_providing_or_integrating_an_ei_does_not_grant_capability_access(self):
        rows = [solution("BS-OWNER"), row("EP-A", "DC-A"),
                row("EI-A", "BS-A", implements=["EP-A"]),
                row("BR-A", "BS-OWNER", dict(extension_positions=[
                    dict(local_id="POS-A", extension_point="EP-A")]))]
        closed = row("DC-A", "BS-OWNER", open_to=["BS-OWNER"])
        check(solution(), closed, *rows)
        current = solution(integrations=[dict(implementation="EI-A", condition="加急", authorized=True)])
        for user in (current, row("DC-B", "BS-A", uses=["DC-A"]),
                     row("ACT-A", "BS-A", auxiliary_domains=["DC-A"])):
            extra = [] if user is current else [solution()]
            with self.subTest(user=user), self.assertRaisesRegex(ValueError, "DC-A.*BS-A.*开放"):
                check(user, *extra, closed, *rows)
        opened = row("DC-A", "BS-OWNER", open_to=["BS-A"])
        graph = check(current, opened, *rows)
        self.assertEqual("EI-A", graph["BS-A"]["selectable_implementations"][0]["implementation"])
        self.assertEqual([("integrates", "EI-A")], graph["BS-A"]["edges"])
        self.assertEqual([], check(current, opened, *rows, visible=list(graph.keys() - {"BS-OWNER"}))
                         ["BS-A"]["selectable_implementations"])

    def test_b06_recursive_extension_calls_across_points_and_subflows(self):
        rows = [solution(), row("DC-A", "BS-A"), row("EP-A", "DC-A"), row("EP-B", "DC-A"),
                flow("BP-MAIN", dict(local_id="POS-SUB", subprocess="BP-CHILD")),
                flow("BP-CHILD", dict(local_id="POS-A", extension_point="EP-A")),
                flow("BP-END")]
        forward = row("EI-A", "BS-A", implements=["EP-A"], calls_points=["EP-B"])
        end = row("EI-B", "BS-A", implements=["EP-B"], calls_processes=["BP-END"])
        graph = check(*rows, forward, end)
        self.assertIn(("calls_points", "EP-B"), graph["EI-A"]["edges"])
        self.assertNotIn("target", graph["EP-B"])
        for back in (dict(calls_points=["EP-A"]), dict(calls_processes=["BP-MAIN"])):
            with self.subTest(back=back), self.assertRaisesRegex(ValueError, "EP-A.*EP-B.*递归"):
                check(*rows, forward, row("EI-B", "BS-A", implements=["EP-B"], **back))
        with self.assertRaisesRegex(ValueError, "EP-A.*递归"):
            check(*rows, row("EI-A", "BS-A", implements=["EP-A"], calls_points=["EP-A"]))

    def test_b06_recursion_can_pass_through_activity_and_rule_positions(self):
        rows = [solution(), row("DC-A", "BS-A"), row("EP-A", "DC-A"),
                flow("BP-A", dict(local_id="POS-CHECK", activity="ACT-CHECK")),
                row("EI-A", "BS-A", implements=["EP-A"], calls_processes=["BP-A"])]
        slot = dict(extension_positions=[dict(local_id="POS-RATE", extension_point="EP-A")])
        rule = row("BR-RATE", "BS-A", slot)
        check(*rows, rule, row("ACT-CHECK", "BS-A"))
        for path in ([row("ACT-CHECK", "BS-A", slot)],
                     [row("ACT-CHECK", "BS-A", rules=["BR-RATE"]), rule]):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "BP-A.*EP-A.*递归"):
                check(*rows, *path)

    def test_cross_solution_extension_calls_require_access_to_the_called_dc(self):
        rows = [solution(), solution("BS-OTHER"), row("DC-A", "BS-A"),
                row("EP-A", "DC-A"), row("EP-B", "DC-B")]
        for caller in (flow("BP-MAIN", dict(local_id="POS-B", extension_point="EP-B")),
                       row("EI-A", "BS-A", implements=["EP-A"], calls_points=["EP-B"])):
            with self.subTest(caller=caller):
                with self.assertRaisesRegex(ValueError, "DC-B.*BS-A.*开放"):
                    check(*rows, row("DC-B", "BS-OTHER"), caller)
                check(*rows, row("DC-B", "BS-OTHER", open_to=["BS-A"]), caller)

    def test_integration_authorization_is_unambiguous_per_solution_and_condition(self):
        rows = [row("DC-A", "BS-A"), row("EP-A", "DC-A"), row("EI-A", "BS-A", implements=["EP-A"]),
                flow("BP-A", dict(local_id="POS-A", extension_point="EP-A"))]
        grant = dict(implementation="EI-A", condition="境内", authorized=True)
        for other in (grant, dict(grant, authorized=False)):
            with self.assertRaisesRegex(ValueError, "BS-A.*EI-A.*条件"):
                check(solution(integrations=[grant, other]), *rows)
        current = solution(integrations=[grant, dict(grant, condition="境外", authorized=False)])
        self.assertEqual([grant], check(current, *rows)["BS-A"]["selectable_implementations"])
