"""工单 15 的内存走查。输入是本单的合成凭据，不访问或更新库存、支付账。"""
from datetime import datetime


def fact(identity, at):
    # 例中交易方写入当场取得凭据，外部支付发生与核实时间另计。
    return dict(fact_id=identity, occurred_at=at, confirmed_at=at)


class Order:
    def __init__(self, order_id, request, items, at):
        if not items:
            raise ValueError("订单至少有一项")
        self.order_id = order_id
        self.items = dict(enumerate(items, start=1))
        self.state = "待确认"
        self.locked = False
        self.payment = None
        self.timeout = None
        self.notifications = {}
        self.evidence = {"BE-CREATED": fact(request, at)}

    def lock_stock(self):
        self.locked = True

    def payment_due(self):
        if self.state == "待确认" and not self.payment and not self.timeout:
            self.timeout = "请求关闭支付"

    def close_result(self, *, at, closed=None, paid=None):
        if self.timeout not in ("请求关闭支付", "查证或人工接管"):
            return
        if paid is True:
            self.timeout = "终止取消，核实支付"
        elif closed is True and paid is False:
            self.state = "已取消"
            self.timeout = "超时取消"
            self.evidence["BE-CANCELLED"] = fact(self.order_id + "/TR-CANCEL", at)
        else:
            self.timeout = "查证或人工接管"

    def notify_payment(self, message_id, received_at):
        self.notifications[message_id] = received_at

    def verify_payment(self, occurred_at, verified_at):
        if not occurred_at or not verified_at:
            raise ValueError("支付发生与核实时间缺证")
        occurred = datetime.fromisoformat(occurred_at)
        verified = datetime.fromisoformat(verified_at)
        if not occurred.tzinfo or not verified.tzinfo or occurred > verified:
            raise ValueError("支付时间缺少时区或核实早于发生")
        self.payment = (occurred_at, verified_at)
        if self.timeout:
            self.timeout = "终止取消"

    def confirm(self, at):
        if self.state == "待确认" and self.locked and self.payment:
            self.state = "已确认"
            self.evidence["BE-CONFIRMED"] = fact(self.order_id + "/TR-CONFIRM", at)


def create(orders, request, items, at):
    """本例每个请求对应一笔订单，重放沿用首次创建凭据。"""
    if request not in orders:
        orders[request] = Order(f"O{len(orders) + 1}", request, items, at)
    return orders[request]
