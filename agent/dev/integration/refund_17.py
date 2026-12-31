"""工单 17 · 同一批合成订单共用一个退款台账。真实支付、库存与生产运行 UNVERIFIED。"""
from threading import Lock

from dev.integration.order_creation_15 import Order


def cancellation_id(order: Order):
    record = order.evidence.get("BE-CANCELLED")
    if (order.state == "已取消" and record and record.get("occurred_at")
            and record.get("confirmed_at") and record.get("fact_id") == order.order_id + "/TR-CANCEL"):
        return record["fact_id"]


class Refunds:
    def __init__(self, reservations=None):
        # 工单 15 仅记录是否锁定，此处补充合成订单号到库存预占号的映射。
        self._reservations = dict(reservations or {})
        self._lock = Lock()
        self._applications = {}

    def create(self, order: Order, parts):
        key = cancellation_id(order)
        if not key or not order.payment:
            return None
        with self._lock:
            if key not in self._applications:
                self._applications[key] = Refund(key, parts)
            return self._applications[key]

    def handoff(self, order: Order, release_receipts):
        """库存方的释放回执按预占号索引。交接完成后仍独立跟踪到账。"""
        key = cancellation_id(order)
        reservation = self._reservations.get(order.order_id)
        if not key or not reservation or not (release_receipts.get(reservation) or "").strip():
            return "待核实"
        refund = self._applications.get(key)
        if order.payment and not (refund and refund.accepted):
            return "待核实"
        return "交接完成"


class Refund:
    def __init__(self, cancellation_id, parts):
        self.cancellation_id = cancellation_id
        self._parts = frozenset(parts)
        if not self._parts or not all(part.strip() for part in self._parts):
            raise ValueError("缺少应退款的支付分项")
        self.state = "待提交"
        self._accepted = {}
        self._arrived = {}

    @property
    def request(self):
        return self.cancellation_id + "/REFUND"

    @property
    def accepted(self):
        return self._parts == self._accepted.keys()

    @property
    def arrived(self):
        return self._parts == self._arrived.keys()

    def submit(self):
        if self.state in ("待提交", "可重试"):
            self.state = "已提交"
            return self.request

    def _record(self, evidence, request, part, receipt):
        # 本例支付方的每份凭据只证明一个分项的一种事实。
        if (self.state != "待提交" and request == self.request and part in self._parts
                and receipt and receipt.strip() and receipt not in self._accepted.values()
                and receipt not in self._arrived.values()):
            evidence.setdefault(part, receipt)
            if self.state == "可重试":
                self.state = "人工接管"

    def accept(self, request, part, receipt):
        self._record(self._accepted, request, part, receipt)
        if self.accepted:
            self.state = "已受理"

    def arrive(self, request, part, receipt):
        self._record(self._arrived, request, part, receipt)

    def timeout(self):
        if self.state == "已提交":
            self.state = "查询中"
            return "查询受理", self.request

    def query_result(self, request, result, receipt=None, *, part=None):
        if self.state != "查询中":
            return
        if request == self.request and receipt and receipt.strip():
            if result == "已受理" and part in self._parts:
                self.accept(request, part, receipt)
                return
            if result == "未受理" and part is None and not self._accepted and not self._arrived:
                self.state = "可重试"
                return
        self.state = "人工接管"
