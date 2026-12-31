"""I03 · 工单 15 先款后货。所有输入均为合成样例，业务执行 UNVERIFIED。"""
from pathlib import Path
import unittest

import yaml

from dev.integration.order_creation_15 import Order, create
from modules.knowledge.authoring.production.build.sources import sections
from modules.knowledge.ontology.model.src.definitions import preview

ROOT = Path(__file__).resolve().parents[3]
EXAMPLE = ROOT / "examples/ecommerce"


CREATED = "2026-01-01T10:00:00Z"
PAID = "2026-01-01T10:01:00Z"
VERIFIED = "2026-01-01T10:04:00Z"
CONFIRMED = "2026-01-01T10:05:00Z"
LATE = "2026-01-01T10:08:00Z"


def snapshot(*orders):
    inventory = yaml.safe_load((EXAMPLE / "candidates.yaml").read_text("utf-8"))
    case = yaml.safe_load((EXAMPLE / "creation_15.yaml").read_text("utf-8"))
    rows = [row for path in sorted(EXAMPLE.glob("*/knowledge/*/chapters/*.md"))
            for row, _ in sections(path.relative_to(ROOT).as_posix(), path.read_bytes())]
    # 保留旧章节的 BO-ORDER、PL-ORDER 和系统引用。候选 refs 不是关系或编排。
    by_id = {row["local_id"]: row for row in rows}
    for kind, group in inventory["groups"].items():
        for item in group["items"]:
            key = item["id"]
            if key in case["attributes"] and key not in by_id:
                rows.append(dict(type=kind, local_id=key, host=group["host"],
                                 relations=item.get("relations", {})))
    for row in rows:
        key = row["local_id"]
        if key in case["attributes"]:
            row["attributes"] = case["attributes"][key]
            if key in case["rules"]:
                row["relations"]["rules"] = [case["rules"][key]]
            if row["type"] == "BE":
                row["attributes"]["observations"] = [
                    order.evidence[key] for order in orders if key in order.evidence
                ]
    return dict(model=inventory["model"], validation="full", definitions=rows)


class OrderCreation(unittest.TestCase):
    def test_b19_creation_writes_one_order_with_internal_lines(self):
        model = snapshot()
        graph = preview(model)
        self.assertEqual("买家创建订单", graph["SCN-CREATE"]["goal"])
        self.assertEqual([("scenario", "BP-CREATE")], graph["SCN-CREATE"]["incoming"])
        self.assertIn(("activity", "BP-CREATE"), graph["ACT-CREATE"]["incoming"])
        self.assertIn(("writes", "ACT-CREATE"), graph["BO-ORDER"]["incoming"])
        self.assertNotIn("PART-ITEM", graph)
        attrs = {r["local_id"]: r["attributes"] for r in model["definitions"] if "attributes" in r}
        self.assertEqual([dict(bo="BO-ORDER", instance="新订单", components=["PART-ITEM"])],
                         attrs["ACT-CREATE"]["writes"])
        self.assertEqual(["BO-ORDER/TR-CONFIRM"], graph["ACT-CONFIRM"]["triggers"])
        self.assertNotEqual(graph["BE-CREATED"]["credential"], graph["BE-CONFIRMED"]["credential"])

    def test_b19_confirmation_needs_both_external_results(self):
        with self.assertRaises(ValueError):
            Order("O1", "R1", [], CREATED)
        for locked, paid in ((False, False), (True, False), (False, True), (True, True)):
            with self.subTest(locked=locked, paid=paid):
                order = Order("O1", "R1", ["A", "B"], CREATED)
                self.assertEqual({1: "A", 2: "B"}, order.items)
                self.assertEqual("待确认", order.state)
                if locked:
                    order.lock_stock()
                if paid:
                    order.verify_payment(PAID, VERIFIED)
                order.confirm(CONFIRMED)
                graph = preview(snapshot(order))
                self.assertEqual(["R1"], list(graph["BE-CREATED"]["facts"]))
                self.assertEqual(CREATED, graph["BE-CREATED"]["facts"]["R1"]["occurred_at"])
                facts = graph["BE-CONFIRMED"]["facts"]
                if locked and paid:
                    self.assertEqual("已确认", order.state)
                    self.assertEqual(CONFIRMED, facts["O1/TR-CONFIRM"]["occurred_at"])
                else:
                    self.assertEqual("待确认", order.state)
                    self.assertFalse(facts)

    def test_b20_replay_keeps_original_order_items_and_both_facts(self):
        orders = {}
        first = create(orders, "R1", ["A"], CREATED)
        self.assertIs(first, create(orders, "R1", ["A"], PAID))
        first.lock_stock()
        first.verify_payment(PAID, VERIFIED)
        first.confirm(CONFIRMED)
        replay = create(orders, "R1", ["A"], LATE)
        self.assertIs(first, replay)
        self.assertEqual(1, len(orders))
        self.assertEqual({1: "A"}, replay.items)
        self.assertEqual("已确认", replay.state)
        self.assertEqual(2, len(replay.evidence))
        graph = preview(snapshot(*orders.values()))
        self.assertEqual(CREATED, graph["BE-CREATED"]["facts"]["R1"]["occurred_at"])
        self.assertEqual(CONFIRMED, graph["BE-CONFIRMED"]["facts"]["O1/TR-CONFIRM"]["occurred_at"])

        # 同样的商品可以独立下单，行号只在各自订单内唯一。
        other = create(orders, "R2", ["A"], LATE)
        self.assertNotEqual(first.order_id, other.order_id)
        self.assertEqual({1: "A"}, other.items)
        graph = preview(snapshot(*orders.values()))
        self.assertEqual({"R1", "R2"}, set(graph["BE-CREATED"]["facts"]))
        self.assertEqual(["O1/TR-CONFIRM"], list(graph["BE-CONFIRMED"]["facts"]))

    def test_b21_paid_at_close_stops_timeout_but_requires_verification(self):
        order = create({}, "R1", ["A"], CREATED)
        order.lock_stock()
        order.payment_due()
        self.assertEqual("请求关闭支付", order.timeout)
        order.close_result(paid=True, at=VERIFIED)
        self.assertEqual("终止取消，核实支付", order.timeout)
        order.confirm(VERIFIED)
        self.assertEqual("待确认", order.state)
        self.assertIsNone(order.payment)
        self.assertEqual({"BE-CREATED"}, set(order.evidence))

        order.verify_payment(PAID, VERIFIED)
        self.assertEqual("终止取消", order.timeout)
        order.close_result(closed=True, paid=False, at=CONFIRMED)
        order.confirm(CONFIRMED)
        order.notify_payment("M1", LATE)
        self.assertEqual("已确认", order.state)
        self.assertEqual((PAID, VERIFIED), order.payment)
        graph = preview(snapshot(order))
        self.assertEqual(CONFIRMED, graph["BE-CONFIRMED"]["facts"]["O1/TR-CONFIRM"]["confirmed_at"])

    def test_b22_incomplete_close_requires_investigation_until_closed_and_unpaid(self):
        for closed, paid in ((None, None), (None, False), (True, None), (False, False)):
            with self.subTest(closed=closed, paid=paid):
                order = create({}, "R1", ["A"], CREATED)
                order.payment_due()
                order.close_result(closed=closed, paid=paid, at=VERIFIED)
                self.assertEqual("查证或人工接管", order.timeout)
                self.assertEqual("待确认", order.state)
                self.assertEqual({"BE-CREATED"}, set(order.evidence))

                order.close_result(closed=True, paid=False, at=CONFIRMED)
                order.close_result(closed=True, paid=False, at=LATE)
                self.assertEqual("已取消", order.state)
                self.assertEqual({"BE-CREATED", "BE-CANCELLED"}, set(order.evidence))
                graph = preview(snapshot(order))
                self.assertEqual(["BO-ORDER/TR-CANCEL"], graph["ACT-CANCEL"]["triggers"])
                self.assertEqual(CONFIRMED, graph["BE-CANCELLED"]["facts"]["O1/TR-CANCEL"]["occurred_at"])

    def test_i03_two_goals_with_shared_check_and_no_implied_consumers(self):
        graph = preview(snapshot())
        self.assertEqual({"SCN-CREATE", "SCN-TIMEOUT"},
                         {key for key, node in graph.items() if node["type"] == "SCN"})
        self.assertEqual("超时自动取消", graph["SCN-TIMEOUT"]["goal"])
        self.assertNotEqual(graph["SCN-CREATE"]["result"], graph["SCN-TIMEOUT"]["result"])
        self.assertEqual([("scenario", "BP-TIMEOUT")], graph["SCN-TIMEOUT"]["incoming"])
        self.assertCountEqual([("activity", "BP-TIMEOUT"), ("activity", "BP-CREATE")],
                              graph["ACT-CHECK-PAYMENT"]["incoming"])
        self.assertNotIn("ACT-REGISTER", graph)
        for act, rule in (("ACT-CHECK-INPUT", "BR-CREATE"), ("ACT-CONFIRM", "BR-CONFIRM"),
                          ("ACT-CLOSE-PAYMENT", "BR-TIMEOUT")):
            self.assertIn(("rules", rule), graph[act]["edges"])
        for event in ("BE-CREATED", "BE-CONFIRMED", "BE-CANCELLED"):
            self.assertEqual([], graph[event]["incoming"])

    def test_i03_follow_order_structure_both_ways_with_each_layer_hidden(self):
        model = snapshot()
        graph = preview(model)
        hops = [
            ("BS-EXAMPLE", "primary", "EC-EXAMPLE"),
            ("SCN-CREATE", "belongs_to", "BS-EXAMPLE"),
            ("BP-CREATE", "scenario", "SCN-CREATE"),
            ("BP-CREATE", "activity", "ACT-CREATE"),
            ("BP-CREATE", "activity", "ACT-CONFIRM"),
            ("BP-TIMEOUT", "scenario", "SCN-TIMEOUT"),
            ("BP-TIMEOUT", "activity", "ACT-CLOSE-PAYMENT"),
            ("BP-TIMEOUT", "activity", "ACT-CANCEL"),
            ("ACT-CREATE", "writes", "BO-ORDER"),
            ("ACT-CONFIRM", "writes", "BO-ORDER"),
            ("ACT-CANCEL", "writes", "BO-ORDER"),
            ("AGG-ORDER", "object", "BO-ORDER"),
            ("DD-ORDER", "objects", "BO-ORDER"),
            ("ENT-ORDER", "aggregate", "AGG-ORDER"),
            ("DS-ROW", "carries", "ENT-ORDER"),
        ]
        for source, verb, target in hops:
            self.assertIn((verb, target), graph[source]["edges"], source)
            self.assertIn((verb, source), graph[target]["incoming"], target)

        for layer in ("enterprise", "business", "system", "application"):
            with self.subTest(hidden=layer):
                visible = [key for key, row in graph.items() if row["layer"] != layer]
                partial = preview(dict(model, visible=visible))
                self.assertEqual(set(visible), set(partial))
                for source, verb, target in hops:
                    if source in partial and target not in partial:
                        self.assertNotIn((verb, target), partial[source]["edges"])
                    if target in partial and source not in partial:
                        self.assertNotIn((verb, source), partial[target]["incoming"])

    def test_b21_notifications_cannot_supply_or_retime_payment_evidence(self):
        order = create({}, "R1", ["A"], CREATED)
        order.payment_due()
        order.close_result(at=VERIFIED)
        order.notify_payment("M1", VERIFIED)
        self.assertIsNone(order.payment)
        for times in ((None, VERIFIED), (PAID, None), (VERIFIED, PAID)):
            with self.subTest(times=times), self.assertRaises(ValueError):
                order.verify_payment(*times)
        self.assertEqual("查证或人工接管", order.timeout)
        order.verify_payment(PAID, VERIFIED)
        order.notify_payment("M2", LATE)
        order.confirm(LATE)
        self.assertEqual("待确认", order.state)  # 仍缺库存锁定
        self.assertEqual("终止取消", order.timeout)
        self.assertEqual({"M1": VERIFIED, "M2": LATE}, order.notifications)
        self.assertEqual((PAID, VERIFIED), order.payment)
        self.assertEqual({"BE-CREATED"}, set(order.evidence))
