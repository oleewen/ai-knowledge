"""工单 16 · 每笔合成订单共用一个走查实例，进程内串行判定。真实运行 UNVERIFIED。"""
from dataclasses import dataclass, replace
from datetime import datetime
from threading import Lock

from dev.integration.order_creation_15 import Order, fact


@dataclass(frozen=True)
class Policy:
    version: str
    effective_at: str
    threshold: int


@dataclass(frozen=True)
class Application:
    request: str
    submitted_at: str
    amount: int | None
    basis: str | None
    policy: Policy | None
    conclusion: str = "待复核"
    state: str = "处理中"
    fact_id: str | None = None


class Cancellation:
    def __init__(self, order: Order, buyer, policies):
        self.order = order
        self.buyer = buyer
        self.policies = policies
        self._lock = Lock()
        self._applications = {}
        self._requests = {}
        self._dispatched = set()
        self._fulfillment = None
        self._stopped = None

    @property
    def applications(self):
        with self._lock:
            return tuple(self._applications.values())

    def _policy_at(self, at):
        # 本例各版自生效起替代前版，按业务时点比较，不能按字符串或列表顺序选版。
        submitted = datetime.fromisoformat(at)
        eligible = [p for p in self.policies if datetime.fromisoformat(p.effective_at) <= submitted]
        return max(eligible, key=lambda p: datetime.fromisoformat(p.effective_at), default=None)

    def submit(self, request, actor, at, *, amount=None, basis=None):
        with self._lock:
            if not actor or actor != self.buyer:
                return None
            if request in self._requests:
                return self._applications[self._requests[request]]
            current = next((a for a in self._applications.values() if a.state == "处理中"), None)
            if current is None:
                if self.order.state == "已取消":
                    return None
                current = Application(request, at, amount, basis, self._policy_at(at))
                self._applications[request] = current
            self._requests[request] = current.request
            return current

    def review(self, request, *, approved=None):
        with self._lock:
            app = self._applications[request]
            if app.state != "处理中" or app.conclusion not in ("待复核", "未知"):
                return app
            if not app.policy or not app.basis or app.amount is None or app.amount < 0:
                conclusion = "未知"
            elif app.amount < app.policy.threshold:
                conclusion = "免复核"
            elif approved is True:
                conclusion = "通过"
            elif approved is False:
                conclusion = "驳回"
            else:
                conclusion = "未知"
            state = "已拒绝" if conclusion == "驳回" else "处理中"
            result = replace(app, conclusion=conclusion, state=state)
            self._applications[request] = result
            return result

    def fulfillment(self, state, *, stopped=None):
        """同一订单的交接与取消共用临界区，停止结果仅适用于本次核实。"""
        with self._lock:
            if self.order.state == "已取消":
                return False
            self._fulfillment = state
            self._stopped = stopped
            return True

    def cancel(self, request, at, *, closed=None, paid=None):
        with self._lock:
            order = self.order
            app = self._applications[request]
            if order.state == "已取消" or app.state != "处理中":
                return order.state
            if self._fulfillment == "已发货":
                self._applications[request] = replace(app, state="已拒绝")
                return "转售后"
            if order.payment:
                if app.conclusion not in ("免复核", "通过"):
                    return "待核实"
            elif closed is not True or paid is not False or order.timeout == "终止取消，核实支付":
                return "待核实"
            if self._fulfillment == "已交接":
                if self._stopped is not True:
                    return "待停止确认"
            elif self._fulfillment != "未交接":
                return "查证履约"
            order.state = "已取消"
            if order.timeout:
                order.timeout = "终止取消"
            order.evidence["BE-CANCELLED"] = dict(
                fact(order.order_id + "/TR-CANCEL", at), cause="买家取消", request=request)
            return order.state

    def timeout(self, at, *, closed=None, paid=None):
        """到期路径沿用工单 15 的关单判定，胜出后单独结清已有申请。"""
        with self._lock:
            order = self.order
            if order.state == "已取消" or order.payment or self._fulfillment != "未交接":
                return
            order.payment_due()
            order.close_result(at=at, closed=closed, paid=paid)
            if order.state == "已取消":
                record = order.evidence["BE-CANCELLED"]
                record.update(cause="超时取消", request=None)
                for app in self._applications.values():
                    if app.state == "处理中":
                        self._settle(app, record)
                        break

    def settle(self, request, *, failed=False):
        with self._lock:
            app = self._applications[request]
            record = self.order.evidence.get("BE-CANCELLED")
            if failed or not record or app.state != "处理中":
                return app
            return self._settle(app, record)

    def _settle(self, app, record):
        if record["cause"] == "超时取消":
            state = "已关闭"
        elif record["request"] == app.request:
            state = "已批准"
        else:
            return app
        settled = replace(app, state=state, fact_id=record["fact_id"])
        self._applications[app.request] = settled
        return settled

    def dispatch(self):
        """只返回本次新增的请求，不推断外部执行或到账。"""
        with self._lock:
            record = self.order.evidence.get("BE-CANCELLED")
            if not record or record["fact_id"] in self._dispatched:
                return ()
            self._dispatched.add(record["fact_id"])
            requests = []
            if self.order.locked:
                requests.append("请求释放库存")
            if self.order.payment:
                requests.append("请求退款")
            return tuple(requests)
