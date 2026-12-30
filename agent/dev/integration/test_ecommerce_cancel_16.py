"""I03 · 16 · 合成订单、金额（分）、时点和凭据，真实业务与运行 UNVERIFIED。"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import Barrier
import unittest

import yaml

from dev.integration.test_ecommerce_creation_15 import EXAMPLE, snapshot
from modules.knowledge.ontology.model.src.definitions import preview
from dev.integration.cancellation_16 import Cancellation, Policy
from dev.integration.order_creation_15 import create


CREATED = "2026-01-01T10:00:00Z"
PAID = "2026-01-01T10:01:00Z"
SUBMITTED = "2026-01-01T10:02:00Z"
CANCELLED = "2026-01-01T10:05:00Z"
LATE = "2026-01-01T10:08:00Z"


V1 = Policy("条款一", CREATED, 1000)


def scenario(paid=True, policies=(V1,)):
    order = create({}, "R1", ["A"], CREATED)
    order.lock_stock()
    if paid:
        order.verify_payment(PAID, PAID)
        order.confirm(PAID)
    flow = Cancellation(order, buyer="买家甲", policies=policies)
    flow.fulfillment("未交接")
    return flow


def race(*actions):
    start = Barrier(len(actions))

    def run(action):
        start.wait(timeout=5)
        return action()

    with ThreadPoolExecutor(max_workers=len(actions)) as pool:
        return list(pool.map(run, actions))


def cancellation_snapshot():
    """仅扩充工单 15 的内存预览，四层沿订单结构反查，实际承接 UNVERIFIED。"""
    model = snapshot()
    rows = model["definitions"]
    by_id = {row["local_id"]: row for row in rows}
    inventory = yaml.safe_load((EXAMPLE / "candidates.yaml").read_text("utf-8"))
    write = [dict(bo="BO-CANCELLATION", instance="当前申请")]
    settle = dict(local_id="POS-SETTLE", activity="ACT-SETTLE")
    attrs = {
        "SCN-CANCEL": dict(goal="买家取消订单", trigger="买家申请", scope="发货前",
                           result="取消凭据与结清结果一致"),
        "BP-EXAMPLE": dict(activities=[
            dict(local_id="POS-REGISTER", activity="ACT-REGISTER"),
            dict(local_id="POS-REVIEW", activity="ACT-REVIEW-REFUND"),
            dict(local_id="POS-CANCEL", activity="ACT-CANCEL"), settle],
            intermediate_states=["已取消，申请处理中"], recovery="按原取消凭据幂等结清"),
        "ACT-REGISTER": dict(writes=write),
        "ACT-REVIEW-REFUND": dict(writes=write),
        "ACT-SETTLE": dict(writes=write),
        "BO-CANCELLATION": {}, "BO-REFUND": {}, "BR-REVIEW": {}, "DC-REFUND": {},
    }
    for kind, group in inventory["groups"].items():
        for item in group["items"]:
            key = item["id"]
            if key in attrs:
                row = dict(type=kind, local_id=key, host=group["host"],
                           relations=item.get("relations", {}), attributes=attrs[key])
                rows.append(row)
                by_id[key] = row
    by_id["ACT-REVIEW-REFUND"]["relations"]["rules"] = ["BR-REVIEW"]
    by_id["BO-ORDER"].setdefault("relations", {})["related"] = ["BO-CANCELLATION"]
    by_id["BP-TIMEOUT"]["attributes"]["activities"].append(settle)
    return model


class BuyerCancellation(unittest.TestCase):
    def test_b23_concurrent_requests_share_one_application_only_for_its_owner(self):
        flow = scenario()
        for actor in (None, "买家乙"):
            self.assertIsNone(flow.submit("A", actor, SUBMITTED))
        self.assertFalse(flow.applications)
        first, other = race(lambda: flow.submit("A", "买家甲", SUBMITTED),
                            lambda: flow.submit("B", "买家甲", SUBMITTED))
        self.assertEqual("处理中", first.state)
        self.assertEqual(first, other)
        self.assertEqual((first,), flow.applications)
        self.assertIsNone(flow.submit("A", "买家乙", LATE))
        self.assertEqual(first, flow.submit("A", "买家甲", LATE))

    def test_b24_review_checks_applicability_and_keeps_its_evidence(self):
        for amount, decision, conclusion, state in (
            (999, None, "免复核", "处理中"),
            (1000, True, "通过", "处理中"),
            (1000, False, "驳回", "已拒绝"),
            (1000, None, "未知", "处理中"),
            (None, True, "未知", "处理中"),
        ):
            with self.subTest(amount=amount, decision=decision):
                flow = scenario()
                flow.submit("A", "买家甲", SUBMITTED, amount=amount, basis="实付凭据")
                result = flow.review("A", approved=decision)
                self.assertEqual((amount, "实付凭据", "条款一", 1000, conclusion, state),
                                 (result.amount, result.basis, result.policy.version,
                                  result.policy.threshold, result.conclusion, result.state))
                self.assertEqual(result, flow.submit("A", "买家甲", LATE))
                if state == "处理中":
                    self.assertEqual(result, flow.submit("B", "买家甲", LATE))
                else:
                    self.assertEqual(result, flow.review("A", approved=True))
                    self.assertEqual("B", flow.submit("B", "买家甲", LATE).request)
                    self.assertEqual(result, flow.submit("A", "买家甲", LATE))

    def test_b25_policy_is_frozen_at_submission_even_when_rules_change(self):
        v2 = Policy("条款二", "2026-01-01T18:03:00+08:00", 2000)
        flow = scenario(policies=[v2, V1])
        flow.submit("A", "买家甲", SUBMITTED, amount=1200, basis="实付凭据")
        flow.policies = [v2]
        first = flow.review("A", approved=False)
        self.assertEqual((SUBMITTED, V1, "驳回"), (first.submitted_at, first.policy, first.conclusion))
        flow.submit("B", "买家甲", v2.effective_at, amount=1200, basis="实付凭据")
        second = flow.review("B")
        self.assertEqual((v2, "免复核"), (second.policy, second.conclusion))

        missing = scenario(policies=[v2])
        missing.submit("A", "买家甲", SUBMITTED, amount=1, basis="实付凭据")
        result = missing.review("A", approved=True)
        self.assertIsNone(result.policy)
        self.assertEqual("未知", result.conclusion)

    def test_b24_only_exempt_and_approved_paid_orders_can_cancel(self):
        for policies, amount, basis, decision, allowed in (
            ((V1,), 999, "凭据", None, True),
            ((V1,), 1000, "凭据", True, True),
            ((V1,), 1000, "凭据", False, False),
            ((V1,), 1000, "凭据", None, False),
            ((V1,), 999, None, True, False),
            ((), 999, "凭据", True, False),
        ):
            with self.subTest(policies=policies, amount=amount, decision=decision, basis=basis):
                flow = scenario(policies=policies)
                flow.submit("A", "买家甲", SUBMITTED, amount=amount, basis=basis)
                flow.cancel("A", CANCELLED)
                self.assertEqual("已确认", flow.order.state)
                flow.review("A", approved=decision)
                flow.cancel("A", CANCELLED)
                self.assertEqual("已取消" if allowed else "已确认", flow.order.state)
                self.assertEqual(allowed, "BE-CANCELLED" in flow.order.evidence)

    def test_b26_recheck_after_review_requires_verification_then_stop_confirmation(self):
        flow = scenario()
        flow.submit("A", "买家甲", SUBMITTED, amount=1000, basis="实付凭据")
        self.assertEqual("未知", flow.review("A").conclusion)
        flow.fulfillment("交接在途")
        flow.review("A", approved=True)
        for state, stopped, expected in (
            ("交接在途", True, "查证履约"),
            ("未知", None, "查证履约"),
            ("已交接", None, "待停止确认"),
            ("已交接", False, "待停止确认"),
        ):
            flow.fulfillment(state, stopped=stopped)
            self.assertEqual(expected, flow.cancel("A", CANCELLED))
            self.assertEqual("已确认", flow.order.state)
            self.assertNotIn("BE-CANCELLED", flow.order.evidence)
        flow.fulfillment("已交接", stopped=True)
        self.assertEqual("已取消", flow.cancel("A", LATE))
        self.assertFalse(flow.fulfillment("交接在途"))

    def test_b26_shipped_before_or_during_review_goes_to_after_sales(self):
        for before in (True, False):
            flow = scenario()
            if before:
                flow.fulfillment("已发货")
            flow.submit("A", "买家甲", SUBMITTED, amount=1000, basis="实付凭据")
            if not before:
                flow.fulfillment("已发货", stopped=True)
                flow.review("A", approved=True)
            self.assertEqual("转售后", flow.cancel("A", CANCELLED))
            self.assertEqual("已拒绝", flow.submit("A", "买家甲", LATE).state)
            self.assertEqual("已确认", flow.order.state)
            self.assertNotIn("BE-CANCELLED", flow.order.evidence)

    def test_b27_failed_settlement_retries_against_original_fact_without_recancelling(self):
        flow = scenario()
        flow.submit("A", "买家甲", SUBMITTED, amount=1000, basis="实付凭据")
        reviewed = flow.review("A", approved=True)
        self.assertEqual("处理中", flow.settle("A").state)
        flow.cancel("A", CANCELLED)
        self.assertEqual((PAID, PAID), flow.order.payment)
        self.assertEqual((reviewed,), flow.applications)
        self.assertEqual("买家取消", flow.order.evidence["BE-CANCELLED"]["cause"])
        order = deepcopy(vars(flow.order))
        self.assertEqual(reviewed, flow.settle("A", failed=True))
        self.assertEqual(reviewed, flow.submit("B", "买家甲", LATE))
        flow.cancel("A", LATE)
        settled = flow.settle("A")
        self.assertEqual(("已批准", "O1/TR-CANCEL"), (settled.state, settled.fact_id))
        self.assertEqual(settled, flow.settle("A"))
        self.assertEqual(settled, flow.submit("B", "买家甲", LATE))
        self.assertIsNone(flow.submit("C", "买家甲", LATE))
        self.assertEqual(order, vars(flow.order))

    def test_b28_both_winner_orders_and_concurrent_attempts_preserve_first_cause(self):
        for winner in ("超时取消", "买家取消", None):
            with self.subTest(winner=winner):
                flow = scenario(paid=False)
                flow.submit("A", "买家甲", SUBMITTED)
                flow.order.payment_due()

                def buyer():
                    flow.cancel("A", CANCELLED, closed=True, paid=False)

                def timeout():
                    flow.timeout(CANCELLED, closed=True, paid=False)

                if winner == "超时取消":
                    timeout()
                    buyer()
                elif winner == "买家取消":
                    buyer()
                    timeout()
                else:
                    race(buyer, timeout)
                record = flow.order.evidence["BE-CANCELLED"].copy()
                if winner:
                    self.assertEqual(winner, record["cause"])
                self.assertIn(record["cause"], ("超时取消", "买家取消"))
                if record["cause"] == "超时取消":
                    self.assertEqual("已关闭", flow.applications[0].state)
                else:
                    self.assertEqual("已批准", flow.settle("A").state)
                self.assertEqual("O1/TR-CANCEL", flow.applications[0].fact_id)
                self.assertIsNone(flow.order.payment)
                flow.timeout(LATE, closed=True, paid=False)
                flow.cancel("A", LATE, closed=True, paid=False)
                self.assertEqual(record, flow.order.evidence["BE-CANCELLED"])
                self.assertEqual(CANCELLED, record["occurred_at"])
                self.assertEqual("已取消", flow.order.state)

    def test_b28_dispatch_once_per_cancellation_and_refund_only_if_paid(self):
        for paid in (True, False):
            flow = scenario(paid=paid)
            self.assertEqual((), flow.dispatch())
            if paid:
                flow.submit("A", "买家甲", SUBMITTED, amount=500, basis="实付凭据")
                flow.review("A")
                flow.cancel("A", CANCELLED)
                flow.settle("A", failed=True)
                expected = ("请求释放库存", "请求退款")
            else:
                flow.timeout(SUBMITTED, closed=True)
                self.assertEqual((), flow.dispatch())
                flow.timeout(CANCELLED, closed=True, paid=False)
                self.assertFalse(flow.applications)
                expected = ("请求释放库存",)
            self.assertCountEqual([expected, ()], race(flow.dispatch, flow.dispatch))
            if paid:
                flow.settle("A")
            self.assertEqual((), flow.dispatch())

    def test_i03_cancel_and_review_paths_with_each_layer_hidden(self):
        model = cancellation_snapshot()
        graph = preview(model)
        hops = [
            ("BS-EXAMPLE", "primary", "EC-EXAMPLE"),
            ("SCN-CANCEL", "belongs_to", "BS-EXAMPLE"),
            ("BP-EXAMPLE", "scenario", "SCN-CANCEL"),
            ("BP-EXAMPLE", "activity", "ACT-REVIEW-REFUND"),
            ("ACT-REVIEW-REFUND", "rules", "BR-REVIEW"),
            ("ACT-REVIEW-REFUND", "writes", "BO-CANCELLATION"),
            ("BO-ORDER", "related", "BO-CANCELLATION"),
            ("BP-EXAMPLE", "activity", "ACT-CANCEL"),
            ("BP-TIMEOUT", "activity", "ACT-CANCEL"),
            ("ACT-CANCEL", "writes", "BO-ORDER"),
            ("BP-EXAMPLE", "activity", "ACT-SETTLE"),
            ("BP-TIMEOUT", "activity", "ACT-SETTLE"),
            ("ACT-SETTLE", "writes", "BO-CANCELLATION"),
            ("AGG-ORDER", "object", "BO-ORDER"),
            ("ENT-ORDER", "aggregate", "AGG-ORDER"),
            ("DS-ROW", "carries", "ENT-ORDER"),
        ]
        for source, verb, target in hops:
            self.assertIn((verb, target), graph[source]["edges"])
            self.assertIn((verb, source), graph[target]["incoming"])
        for layer in ("enterprise", "business", "system", "application"):
            visible = [key for key, row in graph.items() if row["layer"] != layer]
            partial = preview(dict(model, visible=visible))
            self.assertEqual(set(visible), set(partial))
            for source, verb, target in hops:
                if source in partial:
                    self.assertEqual(target in partial, (verb, target) in partial[source]["edges"])
                if target in partial:
                    self.assertEqual(source in partial, (verb, source) in partial[target]["incoming"])
