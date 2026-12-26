"""V12 隔离回放。用虚构投递日志验证知识查询，不连接支付系统。"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from modules.knowledge.ontology.query.business_solution import (
    assess_scope, impact_analysis, system_traceability_view,
)


class CancellationReplay(unittest.TestCase):
    def test_timeout_requires_lookup_before_retry_and_one_acceptance(self):
        # 首次超时可能发生在受理前，也可能发生在回执返回途中。
        for accepted in (False, True):
            with self.subTest(accepted=accepted):
                ledger = PaymentLog()
                ledger.submit("O1", "R1", delivered=accepted)
                self.assertEqual("待核实", ledger.status("O1", "R1"))
                ledger.recover("O1", "R1")
                ledger.submit("O1", "R1", delivered=True)
                self.assertEqual(["R1"] if accepted else ["R1", "R1"], ledger.attempts[:-1])
                self.assertEqual(["R1"], ledger.lookups)
                self.assertEqual(["R1"], ledger.acceptances)
                self.assertEqual("已承接", ledger.status("O1", "R1"))
                self.assertEqual("待核实", ledger.status("O2", "R1"))


class PaymentLog:
    def __init__(self):
        self.attempts = []
        self.lookups = []
        self.acceptances = []
        self.orders = {}
        self.receipts = set()

    def submit(self, order, request, *, delivered):
        self.attempts.append(request)
        if delivered and request not in self.orders:
            self.orders[request] = order
            self.acceptances.append(request)

    def recover(self, order, request):
        self.lookups.append(request)
        if request not in self.orders:
            self.submit(order, request, delivered=True)
        if self.orders.get(request) == order:
            self.receipts.add((order, request))

    def status(self, order, request):
        verified = (order, request) in self.receipts
        target = dict(id="refund", linked=verified, evidence=request if verified else None)
        return assess_scope([target])["targets"][0]["status"]


class BuyerJourney(unittest.TestCase):
    def test_missing_payment_consumer_leaves_stock_verifiable(self):
        _, states, changes = replay("跨系统", None, stock_order="O1")
        self.assertEqual("已承接", states["stock"])
        self.assertEqual("待核实", states["refund"])
        self.assertIn("缺少联邦来源库，部分消费者范围未知", changes["unknown_boundaries"])
        self.assertIn("SC-PAY", changes["unknowns"])

    def test_cancel_and_reverse_rule_change(self):
        for mode, payment in [
            ("单体", "APP-ORDER/MS-ORDER/AS-REFUND"),
            ("分应用", "APP-BILL/MS-BILL/AS-REFUND"),
            ("跨系统", "APP-PAY/MS-PAY/AS-REFUND"),
            ("事件驱动", "APP-PAY/MS-PAY/AS-CONSUME"),
        ]:
            with self.subTest(mode=mode):
                trace, targets, changes = replay(mode, payment, stock_order="O1")
                self.assertFalse(changes["unknown_boundaries"])
                impact = {row["id"]: row["status"] for row in changes["consumers"]}
                self.assertEqual("PASS", trace["status"])
                self.assertEqual(["UC-CANCEL"], [uc["id"] for uc in trace["use_cases"]])
                self.assertEqual({"cancel": "已承接", "refund": "已承接", "stock": "已承接"}, targets)
                self.assertEqual("修改", impact["APP-ORDER/MS-ORDER/API-CANCEL"])
                self.assertEqual("仅验证", impact[payment])
                self.assertEqual("仅验证", impact["APP-ORDER/MS-ORDER/AS-RELEASE"])
                self.assertEqual(mode == "事件驱动", "EVT-CANCEL" in impact)
                self.assertEqual(mode == "跨系统", "SC-PAY" in impact)
                self.assertEqual("待核实", replay(mode, payment, stock_order="O2")[1]["stock"])


def replay(mode, payment, *, stock_order):
    buyer = dict(step="ST-CANCEL", role="RR-BUYER", identity={"channel": "web"})
    activity = "ACT-CANCEL"
    trace = system_traceability_view(
        product=dict(id="PD-ORDER", parent="PL-TRADE"),
        systems=[dict(id="SYS-ORDER", product="PD-ORDER")],
        activities=[dict(id=activity)],
        use_cases=[dict(id="UC-CANCEL", activity=activity, **buyer),
                   dict(id="UC-SUPPORT", activity=activity, role="RR-SUPPORT")],
        **buyer)
    uc, = trace["use_cases"]
    # 消费依赖用于反查，不作为本体直接关系写回。
    host = "APP-ORDER/MS-ORDER/"
    cancel = host + "AS-CANCEL"
    release = host + "AS-RELEASE"
    edges = [
        dict(id="SR-CANCEL", depends_on=["BR-CANCEL"], requires_change=True),
        dict(id=uc["id"], depends_on=["SR-CANCEL"]),
        dict(id="SC-CANCEL", depends_on=[uc["id"]]),
        dict(id="AC-CANCEL", depends_on=["SC-CANCEL"]),
        dict(id=cancel, depends_on=["AC-CANCEL"]),
        dict(id=host + "API-CANCEL", depends_on=[cancel], requires_change=True),
        dict(id=release, depends_on=[cancel], regression_only=True),
    ]
    upstream = cancel
    routes = {
        "单体": [],
        "分应用": ["APP-BILL/MS-BILL/API-REFUND"],
        "跨系统": ["SC-PAY", "APP-PAY/MS-PAY/API-REFUND"],
        "事件驱动": ["EVT-CANCEL"],
    }
    for hop in routes[mode] if payment else ["SC-PAY"]:
        edges.append(dict(id=hop, depends_on=[upstream]))
        upstream = hop
    if payment:
        edges.append(dict(id=payment, depends_on=[upstream], regression_only=True))

    # 从已确认的 UC 核对可达执行方。失联的支付库不能提供受理证据。
    forward = impact_analysis(dict(id=uc["id"]), edges, baseline="V12", scope=[mode])
    reachable = {row["id"] for row in forward["consumers"]}

    order, request = "O1", "R1"
    ledger = PaymentLog()
    if payment in reachable:
        ledger.submit(order, request, delivered=True)
        ledger.recover(order, request)
        if mode == "事件驱动":
            ledger.submit(order, request, delivered=True)
    receipts = {cancel: order, release: stock_order}
    targets = []
    for key, service in [("cancel", cancel), ("stock", release)]:
        matched = service in reachable and receipts.get(service) == order
        targets.append(dict(id=key, linked=matched, evidence=service if matched else None))
    states = {row["id"]: row["status"] for row in assess_scope(targets)["targets"]}
    states["refund"] = ledger.status(order, request)
    change = dict(id="BR-CANCEL", federation_readable=bool(payment))
    return trace, states, impact_analysis(change, edges, baseline="V12", scope=[mode])
