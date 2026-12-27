"""工单 13 · 从四层订单样例核对交接凭据。"""
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_four_layer_federation import FourLayerFixture, ROOT, UNIFIED_CLI, _bash5
from test_platform_08 import SUPPLIER, PL
from modules.knowledge.federation.identity_contract import query_identity
from modules.knowledge.federation.identity_handoff import query_handoff
from modules.knowledge.federation.platform_supply import query_supply
from modules.knowledge.federation.system_delivery import service_impact
from modules.knowledge.federation.topology import for_bundle
from modules.knowledge.ontology.query.business_solution import business_event_handoff, business_event_status


def metadata(path):
    return yaml.safe_load(path.read_text().split("---", 2)[1])["ontology"]


def receipt_status(order, events):
    """按样例的关联键核对已出示凭据，不推断支付方内部状态。"""
    if not any(e.get("cancel") == order["cancel"] for e in events):
        return "待核实"
    if not any(e.get("released") == order["reservation"] for e in events):
        return "待核实"
    if not order["paid"]:
        return "免退款"
    refunds = [e for e in events if e.get("request") == order["request"]]
    if not any(e.get("accepted") for e in refunds):
        return "待核实"
    return "已到账" if any(e.get("credited") for e in refunds) else "已受理"


class OrderJourney(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.fx = FourLayerFixture(tmp.name, samples=())
        self.docs = {k: p / "docs" for k, p in self.fx.roots.items()}
        for layer, docs in self.docs.items():
            shutil.copytree(ROOT / layer / "knowledge", docs / "knowledge", dirs_exist_ok=True)
        self.links("enterprise", children=["business", "platform", "fulfilment"])
        for name in ("fulfilment", "platform"):
            docs = self.fx.base / name / "docs"
            docs.mkdir(parents=True)
            trade = self.docs["business"]
            (docs.parent / ".docsconfig").write_text(
                (trade.parent / ".docsconfig").read_text().replace("REPO_DIR=business", f"REPO_DIR={name}"))
            shutil.copytree(trade / "ontology", docs / "ontology")
            self.docs[name] = docs
            self.links(name, "enterprise")
        shutil.copytree(SUPPLIER / "knowledge", self.docs["platform"] / "knowledge")
        self.links("business", "enterprise")
        self.links("system", "business")
        self.links("application", "system")

    def links(self, name, parent=None, children=()):
        links = [dict(type="parent" if key == parent else "child", name=key,
                      repository=f"https://example.org/{key}.git", path="${WORK_SPACE}/" + key, dir="docs")
                 for key in ([parent] if parent else []) + list(children)]
        manifest = yaml.safe_dump({"links": links})
        if name == "fulfilment":
            manifest += """- type: dependency
  name: trade
  target_layer: business
  repository: https://example.org/business.git
  path: ${WORK_SPACE}/business
  dir: docs
  entity_ids: [PL-EXAMPLE]
"""
        (self.docs[name] / "knowledge-links.yaml").write_text(manifest)

    def entity(self, key):
        files = [p for docs in self.docs.values() for p in docs.rglob(key + ".md")]
        self.assertEqual(1, len(files), (key, files))
        return files[0]

    def test_trade_chain(self):
        self.assertEqual({"BS-EXAMPLE", "BS-FULFILLMENT", "BS-LOGISTICS", "BS-TECH"},
                         {p.stem for p in self.docs["enterprise"].glob("knowledge/business/BS/*.md")})
        for key, title in [("BS-EXAMPLE", "交易"), ("PL-EXAMPLE", "订单产品线"),
                           ("PD-EXAMPLE", "订单产品"), ("SYS-EXAMPLE", "订单系统"),
                           ("APP-EXAMPLE", "订单应用")]:
            path = self.entity(key)
            self.assertEqual(title, metadata(path)["title"])
            layer = ROOT / path.relative_to(self.fx.base).parts[0]
            self.assertIn(key, (layer / "INDEX-GUIDE.md").read_text())
        self.assertNotIn("同时维护业务产品和技术服务型产品", self.entity("BS-EXAMPLE").read_text())
        for key, edge in [("PL-EXAMPLE", "parent: BS-EXAMPLE"), ("PD-EXAMPLE", "parent: PL-EXAMPLE"),
                          ("SYS-EXAMPLE", "implements_to: [PD-EXAMPLE]"),
                          ("APP-EXAMPLE", "implements_to: [SYS-EXAMPLE]")]:
            self.assertIn(edge, self.entity(key).read_text())

    def test_navigation_does_not_register_downstream_ids(self):
        downstream = set()
        for layer in ("application", "system", "business", "enterprise"):
            files = [p for p in self.docs[layer].rglob("*.md") if "ontology:" in p.read_text()]
            for path in files:
                if layer == "enterprise" and path.stem != "BS-EXAMPLE":
                    continue
                body = path.read_text().split("---", 2)[-1]
                ids = set(re.findall(r"[A-Z]+-[A-Z0-9]+(?:-[A-Z0-9]+)*", body))
                with self.subTest(entity=path.stem):
                    self.assertFalse(ids & downstream, ids & downstream)
            downstream.update(p.stem for p in files)

    def test_fulfilment_and_supply(self):
        peer = self.docs["fulfilment"]
        shutil.copytree(Path(__file__).parent / "fixtures/fulfilment/docs/knowledge", peer / "knowledge")
        # 仅在履约临时库提供复用步骤需要的活动上下文。
        activity = {
            "DC-VIEW": {},
            "RR-VIEW": dict(authority="查询", operation_scope="核对进度", data_scope="已接订单"),
            "BR-VIEW": dict(policy="仅查询已接订单"),
            "ACT-VIEW": dict(principal_dc="DC-VIEW", responsible_role="RR-VIEW", input="订单号",
                             output="进度", target="核对订单", outcome="已核对", digital_limit="只读",
                             object_actions='{"bo":"BO-ORDER","action":"查询"}', independent_rule="BR-VIEW"),
        }
        trade = self.fx.roots["business"]
        self.fx.roots["business"] = peer.parent
        try:
            self.fx.place([(key.split("-")[0], key, "business", "business", None) for key in activity],
                          rels={"DC-VIEW": "- parent: EC-DELIVERY\n- maps_to: BSD-EXAMPLE-L2\n"}, extras=activity)
        finally:
            self.fx.roots["business"] = trade
        for docs in (peer, self.docs["platform"]):
            run = self.fx.run([_bash5(), str(UNIFIED_CLI), "--json", "--repo", str(docs.parent)])
            checks = json.loads(run.stdout)["checks"]
            self.assertIn(run.returncode, (0, 2), [c for c in checks if c["status"] == "FAIL"])
            self.assertFalse({c["rule"] for c in checks if c["status"] == "UNVERIFIED"} -
                             {"identity.federation_unique", "relations.federation_coverage"})
        source = self.docs["business"]
        contract = query_identity(peer, "BI-ORDER")
        declaration = Path(contract["sources"][-1])
        self.assertTrue(declaration.is_relative_to(peer))
        self.assertEqual("BS-FULFILLMENT", metadata(declaration)["main_definition_bs"])
        self.assertFalse(query_identity(source, "BI-ORDER")["dimensions"]["customer"]["required"])
        self.assertTrue(contract["dimensions"]["customer"]["required"])
        for order, status in [({"customer": "零售"}, "UNVERIFIED"), ({"customer_type": "零售"}, "PASS")]:
            result = query_handoff(source, "BI-ORDER", peer, "BI-ORDER",
                                   values={"region": "跨境"}, sources={"region": "explicit"},
                                   objects={"BO-ORDER": order})
            self.assertEqual(status, result["status"])
            if status == "PASS":
                self.assertEqual("零售", result["values"]["customer"])
                self.assertEqual("business_object_lookup", result["value_sources"]["customer"])

        # 隔离企业库核对实体和分类章，元库 README 另在原目录走查。
        enterprise = self.docs["enterprise"]
        cmd = [_bash5(), str(UNIFIED_CLI), "--json", "--repo", str(enterprise.parent)]
        for path in enterprise.rglob("*.md"):
            if "ontology:" in path.read_text() or path.name == "product-classification.md":
                cmd.extend(["--file", str(path)])
        run = self.fx.run(cmd)
        data = json.loads(run.stdout)
        self.assertIn(run.returncode, (0, 2), [c for c in data["checks"] if c["status"] == "FAIL"])
        context = data["context"]
        reuse = self.entity("BP-REUSE")
        self.assertTrue(reuse.is_relative_to(peer))
        self.assertIn(str(reuse), context["source_hashes"])
        step = json.loads(metadata(reuse)["steps"])[0]
        line, = step["selected_pl"]
        self.assertIn(line, step["candidate_pl"])
        world = for_bundle(peer)
        consumer, = [r for r in world.records if r["id"] == "BP-REUSE"]
        target, status, detail = world.target(consumer, line)
        self.assertEqual("PASS", status, detail)
        original = self.entity(line)
        self.assertEqual(original, Path(target["path"]))
        self.assertNotEqual("PASS", world.target(consumer, "PL-MISSING")[1])
        self.assertEqual(source / "knowledge/product/PL/PL-EXAMPLE/PL-EXAMPLE.md", original)
        self.assertEqual(line, metadata(original)["id"])
        self.assertIn(str(original), context["source_hashes"])
        self.assertEqual({"BS-EXAMPLE": [line], "BS-TECH": [PL]}, context["product_landscape"]["by_bs"])
        roots = list(self.docs.values())
        self.assertEqual("BS-EXAMPLE", query_supply(roots, line)["owner"])
        self.assertEqual([PL, "TC-MESSAGE"], query_supply(roots, line)["consumes"])
        self.assertTrue(self.entity(PL).is_relative_to(self.docs["platform"]))
        self.assertEqual("BS-TECH", query_supply(roots, PL)["owner"])
        self.assertEqual([PL], query_supply(roots, "TC-MESSAGE")["providers"])
        self.assertEqual([line], query_supply(roots, PL)["consumers"])
        # 企业迁移范围限订单交接的 BS、BI 和供给 TC，领域目录由切换票验收。
        scope = self.fx.base / "preview"
        scope.mkdir(parents=True)
        (scope / ".docsconfig").write_text(
            (enterprise.parent / ".docsconfig").read_text().replace("REPO_DIR=enterprise", "REPO_DIR=preview"))
        for folder in ("business/BS", "business/BI", "technical/TC"):
            shutil.copytree(enterprise / "knowledge" / folder, scope / "docs/knowledge" / folder)
        run = self.fx.run([sys.executable, "-m", "modules.knowledge.federation.identity_migration",
                           str(scope), *(str(p.parent) for p in roots if p != enterprise)])
        self.assertTrue(run.stdout, run.stderr)
        preview = json.loads(run.stdout)
        self.assertEqual(0, run.returncode, preview["blockers"])
        self.assertFalse(preview["writes"])
        inbound = {s["id"]: {r["consumer"] for r in s["inbound"] if r["relation"] == "parent"}
                   for s in preview["sources"]}
        self.assertEqual({"BP-EXAMPLE", line}, inbound["BS-EXAMPLE"])
        self.assertEqual({"PD-EXAMPLE"}, inbound[line])
        self.assertTrue({"BS-EXAMPLE", "SYS-EXAMPLE", "APP-EXAMPLE", PL, line} <= set(preview["unchanged"]))

    def test_cancel_chain(self):
        service = service_impact(self.docs["business"], [self.docs["system"], self.docs["application"]], "SC-CANCEL")
        creation = service_impact(self.docs["business"], [self.docs["system"], self.docs["application"]],
                                  "SC-EXAMPLE")
        self.assertEqual(["APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE"], creation["entries"]["AC-EXAMPLE"])
        self.assertEqual("SYS-EXAMPLE", service["system"])
        self.assertEqual(["UC-CANCEL"], service["uses"])
        self.assertEqual({"AC-CANCEL": ["APP-EXAMPLE/MS-EXAMPLE/API-CANCEL"], "AC-RELEASE": []},
                         service["entries"])
        self.assertIn("创建", metadata(self.entity("API-EXAMPLE"))["title"])
        for key, edges in {
            "UC-CANCEL": ["parent: [FT-CANCEL]", "uses_to: [AC-CANCEL]", "uses_to: [AC-RELEASE]",
                          "maps_to: [AB-CANCEL]"],
            "SC-CANCEL": ["implemented_by: [AC-CANCEL]", "implemented_by: [AC-RELEASE]"],
            "API-CANCEL": ["maps_to: UC-CANCEL", "implements_to: [APP-EXAMPLE/MS-EXAMPLE/AS-CANCEL]"],
            "AS-CANCEL": ["implements_to: AC-CANCEL", "C01"],
            "AS-RELEASE": ["implements_to: AC-RELEASE", "C02"],
            "AS-REFUND": ["implements_to: AC-CANCEL", "C03"],
        }.items():
            doc = self.entity(key).read_text()
            for edge in edges:
                self.assertIn(edge, doc)
        self.assertEqual("SC-CANCEL", metadata(self.entity("UC-CANCEL"))["sc_ref"])
        self.assertIn("未支付", self.entity("SR-CANCEL").read_text())
        self.assertIn("库存", self.entity("BP-EXAMPLE").read_text())

    def test_cancel_receipts(self):
        ledger = yaml.safe_load(self.entity("AS-CANCEL").read_text().split("```yaml")[1].split("```")[0])
        orders = ledger["orders"]
        self.assertEqual({"O1", "O2"}, set(orders))
        self.assertFalse(orders["O1"]["paid"])
        self.assertTrue(orders["O2"]["paid"])
        for key, expected in {
            "O1": ["待核实", "免退款"],
            "O2": ["待核实", "待核实", "待核实", "待核实", "已受理", "已受理", "已到账"],
        }.items():
            order = orders[key]
            events = [e for e in ledger["events"] if e["order"] == key]
            states = [receipt_status(order, events[:i]) for i in range(1, len(events) + 1)]
            for field in ("cancel", "released", "accepted") if order["paid"] else ("cancel", "released"):
                incomplete = [e for e in events if field not in e]
                self.assertEqual("待核实", receipt_status(order, incomplete), (key, field))
            self.assertEqual(expected, states)
            self.assertEqual(1, sum("released" in e for e in events))
            payment = [e for e in events if "request" in e]
            if not order["paid"]:
                self.assertFalse(payment)
                continue
            self.assertEqual("待核实", receipt_status(dict(order, request="R3"), events))
            self.assertEqual({"R2"}, {e["request"] for e in payment})
            self.assertEqual(["超时", "查无受理", "重试", "重放", "到账"], [e["action"] for e in payment])
            self.assertEqual(["A2"], [e["accepted"] for e in payment if "accepted" in e])
            self.assertEqual("A2", payment[3]["existing"])

    def test_two_parcels(self):
        sample = yaml.safe_load(self.entity("APP-EXAMPLE").read_text().split("```yaml")[1].split("```")[0])
        event = sample["event"]
        facts = sample["receipts"]
        self.assertEqual(["P1", "P1", "P2"], [row["parcel_id"] for row in facts])
        self.assertEqual("BS-FULFILLMENT", event["producer"])
        self.assertEqual(["BS-EXAMPLE"], event["consumers"])
        for n, expected in enumerate(["NOT_CONFIRMED", "NOT_CONFIRMED", "CONFIRMED"], 1):
            result = business_event_status(event, facts[:n])
            self.assertEqual(expected, result["status"])
            self.assertEqual(["P1"] if n < 3 else ["P1", "P2"], result["received"])
        noise = [dict(facts[2], order="other"), dict(facts[2], parcel_id="P3")]
        self.assertFalse(business_event_status(event, facts[:1] + noise)["confirmed"])
        peer = Path(__file__).parent / "fixtures/fulfilment/docs/knowledge/business/BO/BO-ORDER/BO-ORDER.md"
        topic = yaml.safe_load(peer.read_text().split("```yaml")[1].split("```")[0])
        self.assertEqual("PASS", business_event_handoff(topic)["status"])
        self.assertEqual([event["producer"], *event["consumers"]], topic["sides"])
        self.assertEqual(event["producer"], topic["maintainer"])
        self.assertEqual(event["id"], topic["trigger_event"])
