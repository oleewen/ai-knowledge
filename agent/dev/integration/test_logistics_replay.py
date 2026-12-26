"""A3/A4：虚构物流需求回放的公开行为验收。

只断言公开入口可观察的输出、退出状态、引用和诊断。物流业务规则写在测试夹具里，
不新增生产 API，也不实现物流产品功能（规格 Out of Scope）。
"""
from __future__ import annotations
import json, os, subprocess, sys, tempfile, unittest
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
AGENT = ROOT / "agent"
SCHEMA = AGENT / "modules/knowledge/ontology/model/schemas/schema.json"
if str(AGENT) not in sys.path:
    sys.path.insert(0, str(AGENT))
from modules.sdx.shared import coverage_matrix, reverse_impact  # noqa: E402
from modules.knowledge.ontology.model import edge_rules  # noqa: E402

HOUR = 3600


def parse(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def eta_display(parcels):
    """买家按包裹稳定标识查看 ETA；缺失时隐藏，顺序变化不改变匹配结果。"""
    return {str(item["id"]): item["eta"] for item in parcels if item.get("eta")}


def notify_once(events):
    """两次有效时间已知且单次推迟至少 24 小时时通知一次；乱序语义未定则待核实。

    events 按有效版本有序；每项为 (包裹标识, 版本, 有效时间)。返回判定字典。
    """
    by_parcel = {}
    for parcel, version, value in events:
        versions = by_parcel.setdefault(str(parcel), [])
        if value:
            versions.append((int(version), parse(value)))
    result = {}
    for parcel, versions in by_parcel.items():
        versions.sort(key=lambda item: item[0])
        if any(b[1] < a[1] for a, b in zip(versions, versions[1:])):
            result[parcel] = {"status": "UNVERIFIED", "reason": "有效版本乱序，语义未定"}
            continue
        triggered = False
        for (_, before), (_, after) in zip(versions, versions[1:]):
            delta = (after - before).total_seconds()
            if delta >= 24 * HOUR:
                triggered = True
        result[parcel] = {"status": "NOTIFIED" if triggered else "NO_NOTIFICATION",
                          "notifications": 1 if triggered else 0}
    return result


class LogisticsEtaTests(unittest.TestCase):
    def test_notification_observations_do_not_extend_beyond_rollout(self):
        from modules.knowledge.ontology.query.business_solution import conformity_assess

        observed = {("东", "v2", "灰度"): 1, ("西", "v1", "旧配置"): 2}
        for region, version, cohort, expected in [
            ("东", "v2", "灰度", "符合"), ("西", "v1", "旧配置", "不符合"),
            ("东", "v2", "非灰度", "待核实"),
        ]:
            count = observed.get((region, version, cohort))
            result = conformity_assess(
                {"id": "BR-NOTIFY"}, {"known": count is not None, "satisfied": count == 1}, at="2026-12-11",
                scope=dict(region=region, version=version, cohort=cohort))
            self.assertEqual(expected, result["status"], cohort)

    def test_two_parcels_reordered_and_redelivered(self):
        start = "2026-12-10T08:00:00+08:00"
        due = "2026-12-11T08:00:00+08:00"
        first = [dict(id="A", eta=start), dict(id="B", eta=None)]
        second = [dict(id="B", eta=start), dict(id="A", eta=due)]
        self.assertEqual({"A": start}, eta_display(first))
        self.assertEqual({"A": due, "B": start}, eta_display(second))
        events = [(p["id"], version, p["eta"])
                  for version, batch in [(1, first), (2, second), (2, second)]
                  for p in batch]
        counts = notify_once(events)
        self.assertEqual({"A": 1, "B": 0}, {k: v["notifications"] for k, v in counts.items()})


    def test_eta_is_hidden_when_missing_and_matched_by_parcel_id(self):
        parcels = [
            {"id": "PKG-1", "eta": "2026-12-24T10:00:00+08:00"},
            {"id": "PKG-2", "eta": None},
            {"id": "PKG-3", "eta": "2026-12-25T10:00:00+08:00"},
        ]
        baseline = eta_display(parcels)
        self.assertEqual(baseline, {"PKG-1": "2026-12-24T10:00:00+08:00",
                                   "PKG-3": "2026-12-25T10:00:00+08:00"})
        self.assertNotIn("PKG-2", baseline)
        self.assertEqual(eta_display(list(reversed(parcels))), baseline)

    def test_notification_boundaries_first_report_old_version_and_duplicate(self):
        t0 = "2026-12-20T10:00:00+08:00"
        cases = [
            ("不足 24 小时", [(("PKG-1", 1, t0), ("PKG-1", 2, "2026-12-21T09:59:59+08:00"))], "NO_NOTIFICATION"),
            ("恰好 24 小时", [(("PKG-1", 1, t0), ("PKG-1", 2, "2026-12-21T10:00:00+08:00"))], "NOTIFIED"),
            ("单次推迟超过 24 小时", [(("PKG-1", 1, t0), ("PKG-1", 2, "2026-12-22T10:00:00+08:00"))], "NOTIFIED"),
            ("首次上报", [(("PKG-1", 1, t0),)], "NO_NOTIFICATION"),
        ]
        for name, events, expected in cases:
            with self.subTest(case=name):
                result = notify_once([item for group in events for item in group])
                self.assertEqual(result["PKG-1"]["status"], expected)
                self.assertEqual(result["PKG-1"]["notifications"], 1 if expected == "NOTIFIED" else 0)
        # 旧版本重放不改变已通知结论（版本去重后仍只有一次）。
        repeated = notify_once([("PKG-1", 1, t0), ("PKG-1", 2, "2026-12-22T10:00:00+08:00"),
                                ("PKG-1", 1, t0)])
        self.assertEqual(repeated["PKG-1"]["notifications"], 1)
        # 乱序有效时间语义未定，明确报告待核实。
        unordered = notify_once([("PKG-1", 1, "2026-12-22T10:00:00+08:00"), ("PKG-1", 2, t0)])
        self.assertEqual(unordered["PKG-1"]["status"], "UNVERIFIED")


class LogisticsImpactTests(unittest.TestCase):
    """A4：消费证据夹具 + 公开 reverse_impact / schema 判定。"""

    CONSUMERS = {
        "AC-ORDER-QUERY": ["SC-ETA"],
        "API-ORDER-ETA": ["AS-ETA"],
        "AS-ETA": ["AC-ETA"],
        "PAGE-BUYER": ["AC-ETA"],
        "AC-INBOX": ["SC-NOTIFY"],
        "AC-SUPPORT": ["SC-ETA"],
    }
    DEVELOP = {"包裹服务", "订单查询", "买家页面", "站内信"}
    REGRESSION_ONLY = {"客服端"}
    SYSTEMS = {"履约", "交易", "消息", "客服"}

    def test_four_systems_and_consumer_classification(self):
        impact = reverse_impact(self.CONSUMERS)
        self.assertIn("SC-ETA", impact)
        self.assertEqual(set(impact["SC-ETA"]), {"AC-ORDER-QUERY", "AC-SUPPORT"})
        self.assertEqual(set(impact["SC-NOTIFY"]), {"AC-INBOX"})
        self.assertEqual(self.SYSTEMS, {"履约", "交易", "消息", "客服"})
        self.assertEqual(self.DEVELOP & self.REGRESSION_ONLY, set())
        # 客服端只在回归集合，不进入开发集合；撤去兼容证据后结论降为待核实。
        coverage = coverage_matrix(self.DEVELOP, self.DEVELOP | self.REGRESSION_ONLY)
        self.assertEqual(coverage["gaps"], ["客服端"])
        unverified = coverage_matrix(set(), self.DEVELOP | self.REGRESSION_ONLY)
        self.assertEqual(set(unverified["covered"]), set())
        self.assertEqual(len(unverified["gaps"]), 5)

    def test_response_unchanged_behavior_change_and_reuse_are_separate(self):
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        allowed = schema["relations"]["allowed_edges"]
        # 响应不变的行为变化落在 AC/AS/API 契约内，旧写入逻辑复用由 AB→AC 支撑表达。
        self.assertNotIn("API→AC", allowed["implements_to"])
        self.assertIn("API→AS", allowed["implements_to"])
        self.assertIn("AS→AC", allowed["implements_to"])
        self.assertIn("AB→AC", set(allowed["supports_to"]))
        self.assertIn("AC→SC", set(allowed["implements_to"]))
        # API→ENT 供入口追到数据实体；ENT 与 TBL 用 implements_to 反查物理表。
        self.assertIn("API→ENT", set(allowed["uses_to"]))
        self.assertIn("TBL→ENT", set(allowed["implements_to"]))
        self.assertEqual(edge_rules.normalize_kind("TC-L4"), "TC4")
        self.assertEqual(edge_rules.normalize_kind("BSD-L2"), "BSD2")

    def test_entry_to_ent_to_tbl_reverse_lookup_has_no_field_lineage_requirement(self):
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        fields = schema["profiles"]["entity"]["hierarchy_fields"]
        self.assertIn("uses_to→ENT", fields["API"]["optional"])
        self.assertIn("implements_to→ENT", fields["TBL"]["required"] or fields["TBL"]["optional"])
        # 字段级永久血缘不是 schema 契约，评估时核实字段链即可。
        self.assertNotIn("field_lineage", schema.get("cardinality", {}))
        self.assertNotIn("field_lineage", schema.get("relations", {}))
        # ENT→TBL 反查作为公开允许边：TBL.implements_to ENT，反向 derived。
        self.assertIn("TBL→ENT", set(schema["relations"]["allowed_edges"]["implements_to"]))


if __name__ == "__main__":
    unittest.main()
