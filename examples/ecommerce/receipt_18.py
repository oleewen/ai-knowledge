"""18 · B32 隔离走查。报告中的 receipt 代表履约方已核实的物流回单，通知可单独送达。"""
from datetime import datetime
from pathlib import Path

import yaml

from modules.knowledge.authoring.production.build.sources import sections
from modules.knowledge.ontology.model.src.definitions import preview
from modules.knowledge.ontology.query.business_solution import business_event_status


EXAMPLE = Path(__file__).parent


def chapter_rows(layer):
    for path in sorted((EXAMPLE / layer).glob("knowledge/*/chapters/*.md")):
        for row, _ in sections(str(path), path.read_bytes()):
            yield row


def signoff_snapshot(receipts):
    """§3.3 走查用的物流事实与履约 BP，正式身份、消费关系及运行均为 UNVERIFIED。"""
    rows = list(chapter_rows("enterprise"))
    observations = []
    for report in receipts:
        fact = dict(report["receipt"], fact_id=f"{report['order']}/{report['parcel_id']}")
        if "message_id" in report:
            fact["message_id"] = report["message_id"]
        observations.append(fact)
    rows.append(dict(type="BE", local_id="BE-SIGNED", host="BS-LOGISTICS",
                     attributes=dict(subject="包裹", scope="本次订单交付", credential="物流签收回单",
                                     identity_basis="订单号和包裹号", observations=observations)))
    use = dict(event="BE-SIGNED", purpose="advance", mode="verify_existing",
               correlation="订单号", match="必要包裹号", completion="全部必要包裹签收")
    rows.append(dict(type="BP", local_id="BP-VERIFY-PARCELS", host="BS-FULFILLMENT",
                     attributes=dict(consumptions=[use])))
    return dict(model="definitions-2", validation="full", definitions=rows)


def walk_receipt(order, reports, *, at, buyer_confirmed_at=None, verified_at=None):
    """截至 at 重放。verified_at 仅指交易方核实完成条件通过的实际时刻。"""
    expected = set(order["expected"])
    required = [r for r in reports
                if r["order"] == order["order"] and r["parcel_id"] in expected
                and r.get("receipt") and datetime.fromisoformat(r["receipt"]["confirmed_at"]) <= at]
    status = business_event_status(dict(order=order["order"], expected=expected), required)
    facts = preview(signoff_snapshot(required))["BE-SIGNED"]["facts"]
    result = dict(received=status["received"], signoffs=facts, completed_at=None)
    if not status["confirmed"]:
        return dict(result, purchase_ended_at=None, deadline=None,
                    verification_due=buyer_confirmed_at is not None and buyer_confirmed_at <= at)
    end = max(datetime.fromisoformat(r["occurred_at"]) for r in facts.values())
    deadline = end + order["window"]
    trigger = min(deadline, buyer_confirmed_at) if buyer_confirmed_at else deadline
    evidence_at = max(datetime.fromisoformat(r["confirmed_at"]) for r in facts.values())
    completed = verified_at if verified_at and max(trigger, evidence_at) <= verified_at <= at else None
    return dict(result, purchase_ended_at=end, deadline=deadline,
                verification_due=at >= trigger and completed is None, completed_at=completed)


def trade_snapshot(order, result):
    """§6.2 模拟交易方确认即留证。真实 BE 成立凭据及运行时间 UNVERIFIED。"""
    inventory = yaml.safe_load((EXAMPLE / "candidates.yaml").read_text("utf-8"))
    group = inventory["groups"]["BE"]
    event = next(item for item in group["items"] if item["id"] == "BE-COMPLETED")
    observations = []
    if result["completed_at"] is not None:
        stamp = result["completed_at"].isoformat()
        observations.append(dict(fact_id=order["order"], occurred_at=stamp, confirmed_at=stamp))
    rows = list(chapter_rows("enterprise"))
    rows.append(dict(type="BE", local_id=event["id"], host=group["host"],
                     attributes=dict(subject="交易订单", scope="本次交易", credential="交易完成确认记录",
                                     identity_basis="订单号", observations=observations)))
    # 仅用样例原有订单链。EVT 对应关系只用于反查演练，生产承接与落库 UNVERIFIED。
    order_chain = {"BSD-EXAMPLE", "BO-ORDER", "PL-ORDER", "PD-ORDER", "SYS-ORDER", "BC-ORDER",
                   "APP-ORDER", "MS-ORDER", "AGG-ORDER", "DD-ORDER", "ENT-ORDER", "DS-ORDER", "DS-ROW"}
    rows.extend(row for layer in ("business", "system", "application")
                for row in chapter_rows(layer) if row["local_id"] in order_chain)
    rows.append(dict(type="EVT", local_id="EVT-COMPLETED", host="SYS-ORDER",
                     relations=dict(direct=[event["id"]])))
    return dict(model=inventory["model"], validation="full", definitions=rows)
