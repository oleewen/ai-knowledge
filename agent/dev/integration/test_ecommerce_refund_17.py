"""I03 · 17 · 合成订单、支付分项及回执。真实执行与生产数据 UNVERIFIED。"""
import unittest

import yaml

from dev.integration.refund_17 import Refunds
from dev.integration.test_ecommerce_cancel_16 import CANCELLED, SUBMITTED, cancellation_snapshot, race, scenario
from dev.integration.test_ecommerce_creation_15 import EXAMPLE
from modules.knowledge.ontology.model.src.definitions import preview


def cancelled(paid=True):
    flow = scenario(paid=paid)
    flow.submit("A", "买家甲", SUBMITTED, amount=500, basis="实付凭据")
    flow.review("A")
    flow.cancel("A", CANCELLED, closed=not paid, paid=paid)
    return flow.order


def refund_snapshot():
    """仅在内存扩充候选编排。系统和应用沿订单结构反查，退款实际承接 UNVERIFIED。"""
    model = cancellation_snapshot()
    rows = model["definitions"]
    groups = yaml.safe_load((EXAMPLE / "candidates.yaml").read_text("utf-8"))["groups"]
    process = next(item for item in groups["BP"]["items"] if item["id"] == "BP-REFUND")
    positions = [dict(local_id="POS-" + key[4:], activity=key) for key in process["refs"]]
    rows.append(dict(type="BP", local_id="BP-REFUND", host=groups["BP"]["host"],
                     attributes=dict(activities=positions, intermediate_states=["待提交", "已提交"],
                                     recovery="超时按原号查证，确认未受理才原号重试，未知转人工")))
    for item in groups["ACT"]["items"]:
        key = item["id"]
        if key in process["refs"]:
            attrs = dict(writes=[dict(bo="BO-REFUND", instance="本次取消的退款申请")])
        elif key in ("ACT-RELEASE", "ACT-HANDOFF"):
            attrs = {}
        else:
            continue
        rows.append(dict(type="ACT", local_id=key, host=groups["ACT"]["host"],
                         relations=item["relations"], attributes=attrs))
    for row in rows:
        if row["local_id"] in ("BP-EXAMPLE", "BP-TIMEOUT"):
            activities = row["attributes"]["activities"]
            activities.append(dict(local_id="POS-RELEASE", activity="ACT-RELEASE"))
            if row["local_id"] == "BP-EXAMPLE":
                activities.append(dict(local_id="POS-REFUND", subprocess="BP-REFUND"))
            activities.append(dict(local_id="POS-HANDOFF", activity="ACT-HANDOFF"))
    return model


class RefundWalkthrough(unittest.TestCase):
    def test_b29_concurrent_creation_and_replay_keep_one_pending_application(self):
        order = cancelled()
        refunds = Refunds()
        first, other = race(lambda: refunds.create(order, {"卡"}),
                            lambda: refunds.create(order, {"卡"}))
        self.assertEqual(("O1/TR-CANCEL", "待提交"), (first.cancellation_id, first.state))
        self.assertIs(first, other)
        self.assertIs(first, refunds.create(order, {"卡"}))

    def test_creation_requires_payment_and_matching_successful_cancellation(self):
        refunds = Refunds()
        self.assertIsNone(refunds.create(cancelled(paid=False), {"卡"}))
        active = scenario().order
        self.assertIsNone(refunds.create(active, {"卡"}))
        active.evidence["BE-CANCELLED"] = cancelled().evidence["BE-CANCELLED"]
        self.assertIsNone(refunds.create(active, {"卡"}))
        for invalid in ({}, {"fact_id": "O1/TR-CANCEL"}, dict(active.evidence["BE-CANCELLED"], fact_id="O2/TR-CANCEL")):
            order = cancelled()
            order.evidence["BE-CANCELLED"] = invalid
            self.assertIsNone(refunds.create(order, {"卡"}))

    def test_b30_submission_is_neither_acceptance_nor_arrival(self):
        refunds = Refunds()
        order = cancelled()
        refund = refunds.create(order, {"卡"})
        self.assertEqual("待提交", refund.state)
        self.assertIsNone(refund.accept("原号", "卡", "提前回执"))
        self.assertEqual("O1/TR-CANCEL/REFUND", refund.submit())
        self.assertIsNone(refund.submit())
        self.assertIs(refund, refunds.create(order, {"卡"}))
        refund.accept("其他请求", "卡", "受理一")
        refund.accept(refund.request, "卡", "")
        self.assertEqual(("已提交", False, False), (refund.state, refund.accepted, refund.arrived))

    def test_b31_only_distinct_payment_receipts_covering_every_part_prove_acceptance(self):
        refunds = Refunds()
        order = cancelled()
        refund = refunds.create(order, {"卡", "余额"})
        request = refund.submit()
        refund.accept(request, "卡", "受理一")
        refund.accept(request, "卡", "受理一")
        refund.accept(request, "外部分项", "受理二")
        refund.accept(request, "余额", "受理一")
        self.assertIs(refund, refunds.create(order, {"卡"}))
        self.assertFalse(refund.accepted)
        refund.accept(request, "余额", "受理二")
        self.assertTrue(refund.accepted)
        self.assertFalse(refund.arrived)

    def test_missing_payment_scope_cannot_count_as_full_evidence(self):
        for parts in (set(), {""}, {"卡", " "}):
            with self.subTest(parts=parts):
                with self.assertRaises(ValueError):
                    Refunds().create(cancelled(), parts)

    def test_timeout_requires_query_before_one_retry_with_original_number(self):
        refund = Refunds().create(cancelled(), {"卡"})
        request = refund.submit()
        refund.query_result(request, "未受理", "未查询")
        self.assertIsNone(refund.submit())
        self.assertEqual(("查询受理", request), refund.timeout())
        self.assertIsNone(refund.submit())
        refund.query_result(request, "未受理", "查证一")
        self.assertEqual(request, refund.submit())
        self.assertIsNone(refund.submit())
        self.assertEqual(("查询受理", request), refund.timeout())
        refund.query_result(request, "已受理", "受理一", part="卡")
        self.assertTrue(refund.accepted)
        self.assertFalse(refund.arrived)
        self.assertIsNone(refund.timeout())
        self.assertIsNone(refund.submit())

    def test_unknown_unproven_or_unrelated_query_requires_takeover(self):
        for result, proof, original in (
            ("未知", None, True), ("未受理", "", True), ("未受理", "查证一", False),
            ("已受理", None, True), ("未受理", "  ", True),
        ):
            with self.subTest(result=result, proof=proof, original=original):
                refund = Refunds().create(cancelled(), {"卡"})
                request = refund.submit()
                refund.timeout()
                refund.query_result(request if original else "别单", result, proof)
                self.assertEqual("人工接管", refund.state)
                self.assertIsNone(refund.submit())
                self.assertFalse(refund.accepted)

    def test_handoff_checks_reservation_and_paid_orders_also_need_full_acceptance(self):
        for paid in (False, True):
            with self.subTest(paid=paid):
                order = cancelled(paid)
                refunds = Refunds(reservations={"O1": "预占一"})
                released = {"预占一": "库存释放回执"}
                self.assertEqual("待核实", refunds.handoff(scenario(paid).order, released))
                for receipts in ({}, {"预占二": "库存释放回执"}, {"预占一": ""}):
                    self.assertEqual("待核实", refunds.handoff(order, receipts))
                if paid:
                    self.assertEqual("待核实", refunds.handoff(order, released))
                    refund = refunds.create(order, {"卡", "余额"})
                    request = refund.submit()
                    refund.accept(request, "卡", "受理一")
                    self.assertEqual("待核实", refunds.handoff(order, released))
                    refund.timeout()
                    refund.query_result(request, "未受理", "与分项冲突")
                    self.assertEqual("人工接管", refund.state)
                    self.assertIsNone(refund.submit())
                    refund.accept(request, "余额", "受理二")
                    self.assertFalse(refund.arrived)
                    self.assertEqual("待核实", refunds.handoff(order, {}))
                self.assertEqual("交接完成", refunds.handoff(order, released))
                order.evidence.pop("BE-CANCELLED")
                self.assertEqual("待核实", refunds.handoff(order, released))

    def test_arrival_needs_independent_payment_evidence_for_each_part(self):
        refund = Refunds().create(cancelled(), {"卡", "余额"})
        refund.accept(refund.request, "卡", "提前受理")
        refund.arrive(refund.request, "卡", "提前到账")
        request = refund.submit()
        refund.accept(request, "卡", "受理一")
        refund.accept(request, "余额", "受理二")
        refund.arrive("别单", "卡", "到账一")
        refund.arrive(request, "卡", "受理一")
        refund.arrive(request, "卡", " ")
        refund.arrive(request, "余额", "到账二")
        refund.arrive(request, "余额", "到账二")
        self.assertFalse(refund.arrived)
        refund.arrive(request, "卡", "到账一")
        self.assertTrue(refund.arrived)
        self.assertTrue(refund.accepted)

    def test_i03_refund_path_with_each_layer_hidden(self):
        model = refund_snapshot()
        graph = preview(model)
        hops = [
            ("BS-EXAMPLE", "primary", "EC-EXAMPLE"),
            ("SCN-CANCEL", "belongs_to", "BS-EXAMPLE"),
            ("BP-EXAMPLE", "scenario", "SCN-CANCEL"),
            ("BP-EXAMPLE", "subprocess", "BP-REFUND"),
            ("BP-EXAMPLE", "activity", "ACT-RELEASE"),
            ("BP-EXAMPLE", "activity", "ACT-HANDOFF"),
            ("BO-CANCELLATION", "related", "BO-REFUND"),
            ("BO-ORDER", "related", "BO-CANCELLATION"),
            ("AGG-ORDER", "object", "BO-ORDER"),
            ("ENT-ORDER", "aggregate", "AGG-ORDER"),
            ("DS-ROW", "carries", "ENT-ORDER"),
        ]
        for activity in ("ACT-CREATE-REFUND", "ACT-SUBMIT-REFUND", "ACT-CHECK-ACCEPTANCE", "ACT-TRACK-REFUND"):
            hops.append(("BP-REFUND", "activity", activity))
            hops.append((activity, "writes", "BO-REFUND"))
        for hidden in (None, "enterprise", "business", "system", "application"):
            visible = [key for key, row in graph.items() if row["layer"] != hidden]
            view = preview(dict(model, visible=visible)) if hidden else graph
            self.assertEqual(set(visible), set(view))
            for source, verb, target in hops:
                self.assertIn(source, graph)
                self.assertIn(target, graph)
                if source in view:
                    self.assertEqual(target in view, (verb, target) in view[source]["edges"])
                if target in view:
                    self.assertEqual(source in view, (verb, source) in view[target]["incoming"])
