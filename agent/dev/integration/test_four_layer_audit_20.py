"""20 · 四层候选联合验收。仅临时库中的设计与合成凭据，真实执行另验。"""
from datetime import datetime, timedelta
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml

from dev.integration.cancellation_16 import Cancellation, Policy
from dev.integration.order_creation_15 import create
from dev.integration.refund_17 import Refunds
from examples.ecommerce.receipt_18 import signoff_snapshot, trade_snapshot, walk_receipt
from modules.knowledge.authoring.production.build.sources import sections

ROOT = Path(__file__).resolve().parents[3]
EXAMPLE = ROOT / "examples/ecommerce"
LAYERS = ("enterprise", "business", "system", "application")
SERVICE = "APP-ORDER/MS-ORDER"


def block(**data):
    return "```yaml knowledge\n" + yaml.safe_dump(data, allow_unicode=True) + "```\n"


def section(title, kind, key, host, **data):
    owner = f"- 宿主: {host}\n" if host else ""
    return f"## {title}\n- 类型: {kind}\n- ID: {key}\n" + owner + block(**data)


def supplement(repo):
    """仅为本次设计走查指定位置和映射。候选 refs 不推导顺序、消费或授权。"""
    groups = yaml.safe_load((EXAMPLE / "candidates.yaml").read_text())["groups"]
    creation = yaml.safe_load((EXAMPLE / "creation_15.yaml").read_text())
    attrs = creation["attributes"]
    rules = dict(creation["rules"])
    rules["ACT-REVIEW-REFUND"] = "BR-REVIEW"
    refund = ["ACT-CREATE-REFUND", "ACT-SUBMIT-REFUND", "ACT-CHECK-ACCEPTANCE", "ACT-TRACK-REFUND"]
    for process, activities in {
        "BP-EXAMPLE": ["ACT-REGISTER", "ACT-REVIEW-REFUND", "ACT-CANCEL", "ACT-SETTLE",
                       "ACT-RELEASE", "BP-REFUND", "ACT-HANDOFF"],
        "BP-REFUND": refund,
        "BP-COMPLETE": ["ACT-CHECK-COMPLETION", "ACT-COMPLETE"],
    }.items():
        attrs[process] = dict(activities=[
            {"local_id": "POS-" + key.split("-", 1)[1],
             "subprocess" if key == "BP-REFUND" else "activity": key} for key in activities])
    for bo, activities in {"BO-CANCELLATION": ["ACT-REGISTER", "ACT-REVIEW-REFUND", "ACT-SETTLE"],
                           "BO-REFUND": refund, "BO-ORDER": ["ACT-COMPLETE"]}.items():
        for key in activities:
            attrs[key] = dict(writes=[dict(bo=bo, instance="当前单据")])
    completed = trade_snapshot({}, {"completed_at": None})
    attrs["BE-COMPLETED"] = next(r["attributes"] for r in completed["definitions"]
                                 if r["local_id"] == "BE-COMPLETED")
    business = repo / "business/knowledge/business/chapters"
    rows = []
    for kind, group in groups.items():
        if kind == "PL":  # 保留 PD-ORDER.line，PL-EXAMPLE 的等价性未核实
            continue
        for item in group["items"]:
            key = item["id"]
            relations = item.get("relations", {})
            if key in rules:
                relations["rules"] = [rules[key]]
            fields = dict(attributes=attrs.get(key, {}), relations=relations)
            if key == "BO-ORDER":
                with (business / "order.md").open("a") as file:
                    file.write("\n" + block(**fields))
            else:
                rows.append(section(item["name"], kind, key, group["host"], **fields))
    for row in signoff_snapshot([])["definitions"]:
        if row["type"] in ("BE", "BP"):
            rows.append(section(row["local_id"], row["type"], row["local_id"], row["host"],
                                attributes=row["attributes"]))
    (business / "audit.md").write_text("".join(rows))
    events = [section(item["name"], "EVT", "EVT-" + item["id"][3:], "SYS-ORDER",
                      relations={"direct": [item["id"]]}) for item in groups["BE"]["items"]]
    events.append(section("状态变更只覆盖部分取消信息", "EVT", "EVT-ORDER-STATUS", "SYS-ORDER",
                          relations={"partial": ["BE-CANCELLED"]}))
    (repo / "system/knowledge/business/chapters/events.md").write_text("".join(events))


class FourLayerAudit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve() / "active"
        for layer in LAYERS:
            shutil.copytree(EXAMPLE / layer, self.repo / layer)
        supplement(self.repo)
        self.git("init", "-qb", "main")
        self.pin()

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, text=True).strip()

    def pin(self):
        self.git("add", *LAYERS)
        self.git("-c", "user.name=Audit", "-c", "user.email=audit@example.invalid",
                 "commit", "-qm", "audit input")
        self.rev = self.git("rev-parse", "HEAD")

    def chapters(self, action, layer="business", *args, fail=False, federated=True):
        skill = {"build": "build", "index": "index"}.get(action, "ontology")
        script = ROOT / f"agent/skills/kn-{skill}/scripts/{skill}.py"
        peers = [arg for other in LAYERS if federated and other != layer
                 for arg in ("--upstream", f"{self.repo / other}@{self.rev}")]
        result = subprocess.run(
            [sys.executable, "-B", script, "chapters", action, "--root", self.repo / layer,
             "--commit", self.rev, "--model", "definitions-2", *peers, *args,
             "--output", self.repo / "derived" / layer], capture_output=True, text=True)
        self.assertEqual(result.returncode, int(fail), result.stderr + result.stdout)
        report = json.loads(result.stdout)
        if not fail:
            self.assertEqual(report["runtime"], "UNVERIFIED")
        return report

    def test_b43_even_a_visible_event_and_application_do_not_prove_execution(self):
        for key in ("EVT-CANCELLED", SERVICE + "/API-CANCEL"):
            result = self.chapters("query", "business", "--id", key)
            self.assertEqual(set(result["entities"]), {key})
            self.assertEqual(result["scope"]["unknown"], [])
            self.assertCountEqual([(p["library"], p["commit"]) for p in result["scope"]["visible"]],
                                  [(layer + "/", self.rev) for layer in LAYERS])

    def test_unlinked_library_in_same_repository_cannot_query_example(self):
        chapter = self.repo / "standalone/knowledge/business/chapters/control.md"
        chapter.parent.mkdir(parents=True)
        chapter.write_text("## 独立域\n- 类型: BD\n- ID: BD-CONTROL\n")
        self.git("add", "standalone")
        self.pin()
        control = self.chapters("query", "standalone", "--id", "BD-CONTROL", federated=False)
        self.assertEqual(set(control["entities"]), {"BD-CONTROL"})
        missing = self.chapters("query", "standalone", "--id", "EVT-CANCELLED",
                                federated=False, fail=True)
        self.assertIn("未找到本库身份 EVT-CANCELLED", missing["error"])

    def test_joint_paths_rebuild_in_both_directions(self):
        graph = {}
        for layer in LAYERS:
            built = self.chapters("build", layer)
            self.assertEqual(built["validation"], "full")
            for key, entity in built["entities"].items():
                self.assertEqual(entity["layer"], layer, key)
                self.assertNotIn(key, graph)
                graph[key] = entity

        hops = [
            ("BS-EXAMPLE", "primary", "EC-EXAMPLE"),
            ("SCN-CREATE", "belongs_to", "BS-EXAMPLE"),
            ("BP-CREATE", "scenario", "SCN-CREATE"),
            ("BP-CREATE", "activity", "ACT-CREATE"),
            ("ACT-CREATE", "writes", "BO-ORDER"),
            ("BP-CREATE", "activity", "ACT-CONFIRM"),
            ("ACT-CONFIRM", "writes", "BO-ORDER"),
            ("SCN-CANCEL", "belongs_to", "BS-EXAMPLE"),
            ("BP-EXAMPLE", "scenario", "SCN-CANCEL"),
            ("BP-EXAMPLE", "activity", "ACT-REVIEW-REFUND"),
            ("ACT-REVIEW-REFUND", "rules", "BR-REVIEW"),
            ("ACT-REVIEW-REFUND", "writes", "BO-CANCELLATION"),
            ("BP-EXAMPLE", "activity", "ACT-CANCEL"),
            ("ACT-CANCEL", "writes", "BO-ORDER"),
            ("BP-EXAMPLE", "activity", "ACT-SETTLE"),
            ("ACT-SETTLE", "writes", "BO-CANCELLATION"),
            ("BP-EXAMPLE", "subprocess", "BP-REFUND"),
            ("BO-CANCELLATION", "related", "BO-REFUND"),
            ("BO-ORDER", "related", "BO-CANCELLATION"),
            ("AGG-ORDER", "object", "BO-ORDER"),
            ("ENT-ORDER", "aggregate", "AGG-ORDER"),
            ("DS-ROW", "carries", "ENT-ORDER"),
            ("DS-ROW", "store_ref", "DS-ORDER"),
            ("AB-CANCEL", "belongs_to", "AGG-ORDER"),
            ("AC-CANCEL", "behaviors", "AB-CANCEL"),
            (SERVICE + "/AS-CANCEL", "implements_to", "AC-CANCEL"),
            (SERVICE + "/API-CANCEL", "implements_to", SERVICE + "/AS-CANCEL"),
            (SERVICE + "/API-CANCEL", "maps_to", "UC-CANCEL"),
            ("UC-CANCEL", "uses", "AC-CANCEL"),
            ("BE-SIGNED", "belongs_to", "BS-LOGISTICS"),
            ("BP-VERIFY-PARCELS", "handles", "BE-SIGNED"),
            ("BP-VERIFY-PARCELS", "belongs_to", "BS-FULFILLMENT"),
            ("SCN-COMPLETE", "belongs_to", "BS-EXAMPLE"),
            ("BP-COMPLETE", "scenario", "SCN-COMPLETE"),
            ("BP-COMPLETE", "activity", "ACT-COMPLETE"),
            ("ACT-COMPLETE", "writes", "BO-ORDER"),
            ("BE-COMPLETED", "belongs_to", "BS-EXAMPLE"),
            ("APP-ORDER", "belongs_to", "SYS-ORDER"),
            ("DS-ROW", "belongs_to", "APP-ORDER"),
        ]
        for activity in ("ACT-CREATE-REFUND", "ACT-SUBMIT-REFUND", "ACT-CHECK-ACCEPTANCE",
                         "ACT-TRACK-REFUND"):
            hops += [("BP-REFUND", "activity", activity), (activity, "writes", "BO-REFUND")]
        for event in ("CREATED", "CONFIRMED", "CANCELLED", "COMPLETED"):
            hops += [("EVT-" + event, "direct", "BE-" + event),
                     ("EVT-" + event, "belongs_to", "SYS-ORDER")]
        hops.append(("EVT-ORDER-STATUS", "partial", "BE-CANCELLED"))
        for source, verb, target in hops:
            self.assertIn([verb, target], graph[source]["edges"], source)
            self.assertIn([verb, source], graph[target]["incoming"], target)

    def test_zero_failures_do_not_close_authorization_and_bad_evt_fails(self):
        rows = [row for path in self.repo.glob("*/knowledge/*/chapters/*.md")
                for row, _ in sections(str(path), path.read_bytes())]
        report = self.validate(rows, 2)
        self.assertEqual(report["status"], "INCOMPLETE")
        self.assertEqual(report["summary"]["FAIL"], 0)
        self.assertEqual([(c["object"], c["rule"]) for c in report["checks"]
                          if c["status"] == "UNVERIFIED"],
                         [("BSD-EXAMPLE", "definitions.bsd.authorization")])
        event = next(row for row in rows if row["local_id"] == "EVT-CANCELLED")
        event["relations"]["direct"] = ["BO-ORDER"]
        failure = self.validate(rows, 1)
        self.assertEqual(failure["status"], "FAIL")
        self.assertIn("EVT-CANCELLED", failure["checks"][0]["evidence"])

    def test_missing_application_does_not_leak_from_derived_index(self):
        self.chapters("build")
        app = self.repo / "application"
        app.rename(self.repo / "offline")
        result = self.chapters("query", "business", "--id", "DS-ROW")
        self.assertEqual(result["scope"]["unknown"], [
            dict(library=str(app), commit=self.rev, status="UNVERIFIED")])
        self.assertEqual(result["entities"], {})
        self.assertEqual(result["status"], "UNVERIFIED")
        self.assertIn("UNVERIFIED", self.chapters("export", fail=True)["error"])

    def validate(self, rows, code):
        cli = ROOT / "agent/modules/knowledge/instance/cli/scripts/validate_knowledge.py"
        snapshot = dict(model="definitions-2", validation="full", definitions=rows)
        result = subprocess.run([sys.executable, "-B", cli, "--definitions", "--json"],
                                input=json.dumps(snapshot), capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        return json.loads(result.stdout)

    def test_paid_cancel_and_two_parcel_completion_are_distinct_orders(self):
        times = [f"2026-05-01T10:{minute:02d}:00+00:00" for minute in range(10)]
        orders = {}
        cancelled, delivered = [create(orders, key, ["商品"], times[0]) for key in ("买家取消", "交付")]
        for order in orders.values():
            order.lock_stock()
            order.verify_payment(times[1], times[2])
        flow = Cancellation(cancelled, "买家", [Policy("V1", times[0], 3000)])
        flow.submit("C1", "买家", times[3], amount=4000, basis="原支付")
        self.assertEqual(flow.review("C1", approved=True).conclusion, "通过")
        flow.fulfillment("已交接", stopped=True)
        self.assertEqual(flow.cancel("C1", times[4]), "已取消")
        ledger = Refunds({cancelled.order_id: "预占1"})
        refund = ledger.create(cancelled, ["卡", "余额"])
        self.assertEqual(flow.settle("C1").fact_id, refund.cancellation_id)
        request = refund.submit()
        refund.accept(request, "卡", "受理1")
        self.assertEqual(ledger.handoff(cancelled, {"预占1": "释放"}), "待核实")
        refund.accept(request, "余额", "受理2")
        self.assertEqual(ledger.handoff(cancelled, {"预占1": "释放"}), "交接完成")
        self.assertFalse(refund.arrived)

        delivered.confirm(times[3])
        self.assertEqual(set(delivered.evidence), {"BE-CREATED", "BE-CONFIRMED"})
        self.assertEqual(set(cancelled.evidence), {"BE-CREATED", "BE-CANCELLED"})
        delivery = dict(order=delivered.order_id, expected=["A", "B"], window=timedelta(minutes=2))
        a, b = [dict(order=delivered.order_id, parcel_id=parcel,
                     receipt=dict(occurred_at=times[start], confirmed_at=times[end]))
                for parcel, start, end in [("A", 4, 8), ("B", 5, 6)]]
        now = datetime.fromisoformat(times[9])
        result = walk_receipt(delivery, [b, b, a], at=now, verified_at=now)
        self.assertEqual(set(result["signoffs"]), {delivered.order_id + "/A", delivered.order_id + "/B"})
        self.assertEqual(result["deadline"], datetime.fromisoformat(times[7]))
        self.assertEqual(result["completed_at"], now)
        self.assertIsNone(ledger.create(delivered, ["卡"]))

    def test_retire_only_after_all_readers_switched_and_old_references_cleared(self):
        legacy = self.repo / "legacy"
        chapter = legacy / "knowledge/business/chapters/creation.md"
        chapter.parent.mkdir(parents=True)
        chapter.write_text(
            section("交易", "BS", "BS-EXAMPLE", "", attributes=dict(
                owner="交易中心", goal="确认订单", boundary="交易", enterprise_parent="零售")) +
            section("创建订单", "ACT", "ACT-CREATE", "BS-EXAMPLE", attributes={}) +
            section("买家创建订单", "BP", "BP-CREATE", "BS-EXAMPLE",
                    attributes=dict(steps=[dict(local_id="ST-MAKE", activity="ACT-CREATE")])))
        self.git("add", "legacy")
        self.pin()
        cli = ROOT / "agent/skills/kn-build/scripts/build.py"
        old = subprocess.run([sys.executable, "-B", cli, "chapters", "build", "--root", legacy,
                              "--output", legacy / "derived", "--commit", self.rev,
                              "--model", "definitions-1"], text=True, capture_output=True)
        self.assertEqual(old.returncode, 0, old.stdout + old.stderr)
        bp = json.loads(old.stdout)["entities"]["BP-CREATE"]
        self.assertEqual(bp["declaration"]["attributes"]["steps"],
                         [dict(local_id="ST-MAKE", activity="ACT-CREATE")])
        before = self.regression()
        self.assertEqual(before["business"]["BP-CREATE"]["positions"]["POS-CREATE"],
                         dict(activity="ACT-CREATE"))
        with self.assertRaises(AssertionError):
            self.check_inventory({k: v for k, v in before.items() if k != "application"})
        reader = self.repo / "unregistered-reader"
        reader.write_text("read current index")
        with self.assertRaises(AssertionError):
            self.check_inventory(before)
        reader.rename(legacy / reader.name)
        notes = self.repo / "business/knowledge/business/chapters/audit.md"
        original = notes.read_bytes()
        notes.write_bytes(original + b"BP-CREATE#ST-MAKE\n")
        with self.assertRaises(AssertionError):
            self.check_inventory(before)
        notes.write_bytes(original)
        self.check_inventory(before)
        legacy.rename(self.repo.parent / "retired")
        self.assertFalse(legacy.exists())
        self.assertEqual(before, self.regression())
        self.check_inventory(before)

    def regression(self):
        """封闭副本的全部读写入口，按同一提交逐层比对，不能只检查进程退出码。"""
        result = {}
        for layer, key in zip(LAYERS, ("BS-EXAMPLE", "BP-CREATE", "EVT-CANCELLED", "DS-ROW"), strict=True):
            built = self.chapters("build", layer)
            self.assertEqual(built["commit"], self.rev)
            self.assertEqual(built["model"], "definitions-2")
            self.assertEqual(built["scope"]["unknown"], [])
            entities = result[layer] = built["entities"]
            self.assertIn(key, entities)
            for action in ("validate", "index", "query", "export"):
                args = ("--id", key) if action == "query" else ()
                checked = self.chapters(action, layer, *args)
                self.assertEqual(checked["changed"], [])
                self.assertEqual(checked["entities"], {key: entities[key]} if args else entities)
        return result

    def check_inventory(self, outputs):
        self.assertEqual(set(outputs), set(LAYERS))
        expected = set()
        for layer, entities in outputs.items():
            base = Path("derived") / layer
            expected.update((base / "templates.json", base / "index.json"))
            for entity in entities.values():
                expected.add(Path(layer) / entity["chapter"])
                expected.add(base / entity["path"])
        actual = set()
        for path in self.repo.rglob("*"):
            name = path.relative_to(self.repo)
            if name.parts[0] in {".git", "legacy"}:
                continue
            self.assertFalse(path.is_symlink(), name)
            if path.is_file():
                actual.add(name)
                self.assertNotRegex(path.read_text(), r"definitions-1|ST-MAKE|legacy/|"
                                    r"\b(steps|extensions|extension_points|extension_bindings)\b", name)
        self.assertEqual(actual, expected)
        self.assertEqual(self.git("diff", "--name-only", self.rev, "--", *LAYERS), "")
