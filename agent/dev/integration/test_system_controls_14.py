"""四层联邦 AC12、AC13 系统承接。"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_system_delivery_13 as delivery
import test_roles_rules_09 as roles

API = "APP-FF/MS-PARCEL/API-ETA"


class Controls(unittest.TestCase):
    declare = delivery.DeliveryTests.declare
    place = roles.ReviewTests.place

    def setUp(self):
        delivery.DeliveryTests.setUp(self)
        delivery.DeliveryTests.scenario(self)
        delivery.DeliveryTests.services(self)
        roles.ReviewTests.policy(self)
        self.place("BR-PAPER")
        self.place("ACT-PAPER", responsible_role="RR-AGENT", independent_rule="BR-PAPER",
                   execution_actor="柜员")
        self.place("ACT-AUDIT", responsible_role="RR-AGENT", independent_rule="BR-REFUND",
                   restrictions="人工复核规程")

    def rule(self, key, clauses, **extra):
        product = self.fx.paths["PD-FF"]
        body = product.read_text()
        if "- children: " + key not in body:
            product.write_text(body.replace("## 跨视角", "- children: " + key + "\n\n## 跨视角"))
        spec = dict(clauses=clauses, uc="UC-FF", entry=API, condition="amount >= threshold",
                    threshold=5000, result="复核", exception="转人工", **extra)
        self.fx.place([("SR", key, "product", "system", None)],
                      rels={key: "- parent: PD-FF\n" + "".join(
                          f"- implements_to: {br}\n" for br in clauses)},
                      extras={key: dict(rule_statements=json.dumps(spec))})

    def test_rules(self):
        self.rule("SR-CHECK", {"BR-REFUND": "第1条", "BR-RETURN": "第2条"})
        self.rule("SR-ALERT", {"BR-REFUND": "第3条"})
        self.rule("SR-LOCAL", {}, basis="系统保护")
        from modules.knowledge.federation.system_controls import trace_rules
        def trace(key, **args):
            return trace_rules(self.biz, self.systems, key, **args)
        self.assertEqual("第2条", trace("SR-CHECK")["rules"]["SR-CHECK"]["clauses"]["BR-RETURN"])
        self.assertEqual("系统保护", trace("SR-LOCAL")["rules"]["SR-LOCAL"]["basis"])
        paper = trace("BR-PAPER")
        self.assertFalse(paper["rules"])
        self.assertEqual("柜员", paper["procedures"]["ACT-PAPER"]["actor"])
        for day, difference in (("2026-06-30", False), ("2026-07-01", True)):
            view = trace("BR-REFUND", day=day, amount=4000, scope={"region": "CN"})
            self.assertEqual({"SR-ALERT", "SR-CHECK"}, set(view["rules"]))
            hit = view["rules"]["SR-CHECK"]
            self.assertEqual({"BR-REFUND": "第1条", "BR-RETURN": "第2条"}, hit["clauses"])
            self.assertEqual(("PD-FF", "UC-FF", API), (hit["product"], hit["uc"], hit["entry"]))
            self.assertEqual(difference, hit["deviation"])
            self.assertEqual(difference, view["policy"]["review_required"])
            self.assertEqual({"role": "RR-AGENT", "actor": None, "restriction": "人工复核规程"},
                             view["procedures"]["ACT-AUDIT"])

    def test_exception(self):
        from modules.knowledge.federation.system_controls import trace_rules
        self.rule("SR-CHECK", {"BR-REFUND": "第1条"})
        exception = dict(effective_from="2026-07-01", effective_to="2026-07-31",
                         applicable_scope={"channel": "store"}, approved=True, basis="门店豁免")
        self.place("BR-REFUND", policy="amount_review", rule_statements=json.dumps([
            dict(effective_from="2026-01-01", threshold=3000, approved=True,
                 applicable_scope={"region": "CN"}, exceptions=[exception])]))
        for day, channel, expected in [("2026-07-31", "store", False),
                                       ("2026-08-01", "store", True),
                                       ("2026-07-31", "web", True), ("2026-07-31", None, None)]:
            scope = {"region": "CN"}
            if channel:
                scope["channel"] = channel
            view = trace_rules(self.biz, self.systems, "BR-REFUND", day=day, amount=4000, scope=scope)
            self.assertIs(expected, view["policy"]["review_required"])

    def test_permissions(self):
        for root, code, operation in [(self.home, "FF", "审核"), (self.away, "WORLD", "查看")]:
            self.fx.roots["system"] = root
            key = "SYS-" + code
            grant = dict(role="RR-AGENT", function="UC-" + code, operation=operation,
                         scope="华东", forbid_self=True)
            self.fx.place([("SYS", key, "application", "system", None)],
                          rels={key: "- implements_to: PD-"+code+"\n"},
                          extras={key: dict(authorization_scope=json.dumps([grant]))})
        self.archive("SYS-FF", self.home)
        from modules.knowledge.federation.system_controls import authorize
        def allowed(code, action, region="华东", actor="甲"):
            return authorize(self.biz, self.systems, "SYS-" + code, "RR-AGENT", "UC-" + code,
                             action, region, actor, "乙")
        self.assertTrue(allowed("FF", "审核"))
        self.assertFalse(allowed("WORLD", "审核"))
        self.assertTrue(allowed("WORLD", "查看"))
        self.assertFalse(allowed("FF", "审核", "华南"))
        self.assertFalse(allowed("FF", "审核", actor="乙"))

    def signal(self, **changes):
        fact = dict(producer="BS-LOGISTICS", objects=["BO-ORDER"], condition="signed",
                    aggregation="all", impact="结算")
        link = dict(objects=["BO-ORDER"], condition="signed", aggregation="all", entry=API)
        link.update(changes)
        self.fx.place([("BE", "BE-DONE", "business", "business", None),
                       ("EVT", "EVT-SIGNED", "business", "system", "BC-SHIPPING")],
                      extras={"BE-DONE": dict(handoff_conditions=json.dumps(fact)),
                              "EVT-SIGNED": dict(handoff_conditions=json.dumps({"BE-DONE": link}))})
        self.fx.place([r for r in delivery.base.federation.SAMPLES if r[0] == "API"],
                      rels={API: "- implements_to: APP-FF/MS-PARCEL\n- implements_to: APP-FF/MS-PARCEL/AS-ETA\n"}, extras={API: dict(entry_type="EVENT")})

    def event(self, *packages):
        from modules.knowledge.federation.business_events import query_event
        return query_event(self.biz, "BE-DONE", consumers=self.systems, order="1",
                           expected=["A", "B"], reports=[("1", "EVT-SIGNED", p, "signed")
                                                        for p in packages])

    def test_propagation(self):
        self.signal()
        self.assertFalse(self.event("A")["established"])
        self.assertFalse(self.event("A", "A")["established"])
        result = self.event("A", "B")
        self.assertTrue(result["established"], result)
        self.assertEqual({API: ["AC-ETA"]}, result["propagation"]["EVT-SIGNED"])
        for mismatch in (dict(objects=["BO-OTHER"]), dict(condition="sent"),
                         dict(aggregation="any"), dict(entry="API-WRONG")):
            self.signal(**mismatch)
            result = self.event("A", "B")
            self.assertFalse(result["established"])
            self.assertEqual("UNVERIFIED", result["status"])

    def test_event_requires_all_targets_but_service_checks_its_own(self):
        from modules.knowledge.federation.system_delivery import service_impact
        self.signal()
        delivery.cross(self.fx, "APP-FF/MS-PARCEL/AS-ETA", "implements_to: AC-UNKNOWN")
        self.assertFalse(self.event("A", "B")["established"])
        entries = service_impact(self.biz, self.systems, "SC-FF")["entries"]
        self.assertEqual({"AC-ETA": [API]}, entries)

    def test_validation(self):
        # 与票 13 相同，汇总目录没有 BI 治理父链。
        self.fx.place([r for r in delivery.base.federation.SAMPLES if r[1] == "BI-ORDER"])
        self.rule("SR-LOCAL", {})
        for name, run in self.fx.three_paths("system").items():
            self.assertEqual(1, run.returncode, name)
            self.assertIn("basis", run.stdout, name)
        self.rule("SR-LOCAL", {}, basis="系统保护")
        self.rule("SR-CHECK", {"BR-REFUND": "第1条"})
        self.signal()
        for name, run in self.fx.three_paths("system").items():
            self.assertIn(run.returncode, (0, 2), (name, run.stdout[-1200:]))

    def archive(self, key, root):
        from modules.knowledge.instance import document
        from modules.knowledge.ontology.model.profile import parse_ontology_profile, render_ontology_profile
        path = str(self.fx.paths[key].relative_to(root))
        baseline, raw = document.snapshot(root, path)
        text = raw.decode()
        profile = parse_ontology_profile(text.replace("已核实。", "归档复核。"))
        body = text.split("---\n", 2)[2]
        preview = document.preview_body(text, 0, len(raw) - len(body.encode()),
                                        render_ontology_profile(profile))
        document.apply_preview(root, path, preview, baseline)

    def test_archive(self):
        self.signal()
        self.rule("SR-CHECK", {"BR-REFUND": "第1条"})
        self.archive("EVT-SIGNED", self.home)
        self.archive(API, self.fx.roots["application"])
        self.archive("SR-CHECK", self.home)
        self.assertTrue(self.event("A", "B")["established"])
        from modules.knowledge.federation.system_controls import trace_rules
        self.assertIn("SR-CHECK", trace_rules(self.biz, self.systems, "BR-REFUND")["rules"])
