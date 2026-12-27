"""AC08、AC09 四层售后承接。"""
import json
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_identity_inheritance_05 as base


def cross(fx, key, edge):
    path = fx.paths[key]
    path.write_text(path.read_text().replace("## 跨视角", "## 跨视角\n\n- " + edge))


class DeliveryTests(unittest.TestCase):
    reports = base.IdentityTests.reports
    declare = base.IdentityTests.declare

    def setUp(self):
        base.IdentityTests.setUp(self)
        self.biz = self.fx.roots["business"] / "docs"
        self.home = self.fx.roots["system"]
        self.away = self.home.with_name("international")
        shutil.copytree(self.home, self.away, ignore=shutil.ignore_patterns("*.md"))
        config = self.away / ".docsconfig"
        config.write_text(config.read_text().replace("REPO_DIR=system", "REPO_DIR=international"))
        self.systems = [self.home / "docs", self.away / "docs"]
        self.fx.place([("PL", "PL-"+line, "product", "business", None)
                       for line in ("RETURN", "PLAN")],
                      rels={"PL-"+line: "- parent: BS-LOGISTICS\n- supports_to: DC-RETURN\n"
                            for line in ("RETURN", "PLAN")})
        for root, code in [(self.home, "FF"), (self.away, "WORLD")]:
            self.fx.roots["system"] = root
            pd = "PD-" + code
            self.fx.place([("SYS", "SYS-"+code, "application", "system", None),
                           ("PD", pd, "product", "system", None),
                           ("FT", "FT-"+code, "product", "system", None)],
                          rels={"SYS-"+code: "- implements_to: "+pd+"\n",
                                pd: "- parent: PL-RETURN\n",
                                "FT-"+code: "- parent: "+("PM-FF" if code == "FF" else pd)+"\n"})
        self.fx.roots["system"] = self.home
        self.fx.place([("PM", "PM-FF", "product", "system", "PD-FF")],
                      rels={"PM-FF": "- parent: PD-FF\n- children: FT-FF\n"})

    def test_product(self):
        from modules.knowledge.federation.system_delivery import product_systems
        self.assertEqual({"SYS-FF": ["PM-FF"]}, product_systems(self.biz, self.systems, "PD-FF"))
        self.assertEqual({"SYS-WORLD": []}, product_systems(self.biz, self.systems, "PD-WORLD"))
        for rel in ("", "- implements_to: PD-FF\n- implements_to: PD-OTHER\n"):
            self.fx.place([("SYS", "SYS-FF", "application", "system", None)],
                          rels={"SYS-FF": rel})
            with self.assertRaisesRegex(ValueError, "主产品"):
                product_systems(self.biz, self.systems, "PD-FF")

    def test_missing_system(self):
        from modules.knowledge.federation.system_delivery import product_systems
        self.fx.place([("PD", "PD-OTHER", "product", "system", None)],
                      rels={"PD-OTHER": "- parent: PL-RETURN\n"})
        with self.assertRaisesRegex(ValueError, "缺少 SYS"):
            product_systems(self.biz, self.systems, "PD-OTHER")

    def scenario(self, selected=True, international_role="RR-AGENT"):
        self.declare("BI-ORDER", [dict(id="region", semantics="售后区域", required=True,
                                       value_sources=["explicit"])])
        self.fx.place([("BD", "BD-ORDER", "business", "enterprise", None),
                       ("EC", "EC-RETURN", "business", "enterprise", "BD-ORDER"),
                       ("BS", "BS-LOGISTICS", "business", "enterprise", None)],
                      rels={"EC-RETURN": "- maps_to: BD-ORDER\n",
                            "BD-ORDER": "- mapped_by: EC-RETURN\n"})
        node = dict(kind="execute", act="ACT-RETURN", actor="客服", mode="auto",
                    condition="已授权", completion="受理", candidate_pl=["PL-RETURN", "PL-PLAN"],
                    selected_pl=["PL-RETURN"] if selected else [])
        steps = [dict(node, id="cn", next=["global"]), dict(node, id="global", responsible_role=international_role, next=["end"]),
                 dict(kind="terminate", id="end", outcome="结束")]
        self.fx.place([(key.split("-")[0], key, "business", "business", None)
                       for key in ("SCN-RETURN", "BP-RETURN", "ACT-RETURN", "RR-AGENT",
                                   "DC-RETURN", "BR-RETURN")],
                      rels={"DC-RETURN": "- maps_to: BD-ORDER\n- parent: EC-RETURN\n- supported_by: PL-PLAN\n- supported_by: PL-RETURN\n"}, extras={
            "RR-AGENT": dict(authority="受理", operation_scope="退货", data_scope="本区域"),
            "SCN-RETURN": dict(composition='["BP-RETURN"]'),
            "BP-RETURN": dict(steps=json.dumps(steps)),
            "ACT-RETURN": dict(principal_dc="DC-RETURN", responsible_role="RR-AGENT",
                               independent_rule="BR-RETURN", target="售后", input="申请",
                               output="回执", outcome="受理", digital_limit="线上",
                               object_actions=json.dumps(dict(bo="BO-ORDER", action="退货")))})
        for root, code, region in [(self.home, "FF", "cn"), (self.away, "WORLD", "global")]:
            self.fx.roots["system"] = root
            uc = "UC-" + code
            self.fx.place([("UC", uc, "product", "system", None)],
                          rels={uc: "- parent: FT-"+code+"\n- implements_to: ACT-RETURN\n"},
                          extras={uc: dict(identity_contract="BI-ORDER", role=international_role if region == "global" else "RR-AGENT",
                                           usage_scope="BP-RETURN#" + region,
                                           condition=json.dumps(dict(region=region)),
                                           sc_ref="SC-" + code)})
            ft = self.fx.paths["FT-"+code]
            ft.write_text(ft.read_text().replace("## 跨视角", "- children: "+uc+"\n\n## 跨视角"))
        self.fx.roots["system"] = self.home

    def trace(self, **criteria):
        from modules.knowledge.federation.system_delivery import trace_delivery
        return trace_delivery(self.biz, self.systems, None, "SCN-RETURN", "线上",
                              **criteria)

    def test_validation(self):
        self.scenario()
        self.services()
        for cli, code, report in self.reports("enterprise"):
            self.assertIn(code, (0, 2), str(report))
        # 汇总目录没有治理父链。BI 的维度声明已在企业原库核实。
        self.fx.place([r for r in base.federation.SAMPLES if r[1] == "BI-ORDER"])
        for layer in ("business", "system", "application"):
            for cli, run in self.fx.three_paths(layer).items():
                with self.subTest(cli=cli, layer=layer):
                    self.assertIn(run.returncode, (0, 2), run.stdout[-1300:])

    def test_selection(self):
        self.scenario()
        self.services()
        from modules.knowledge.federation.system_delivery import candidate_lines
        self.assertEqual(["PL-PLAN", "PL-RETURN"], candidate_lines(self.biz, self.systems, "DC-RETURN"))
        view = self.trace()
        self.assertEqual({"UC-FF", "UC-WORLD"}, set(view["candidates"]))
        self.assertTrue(view["gaps"])
        self.assertFalse(view["matches"])
        for region, code in [("cn", "FF"), ("global", "WORLD")]:
            args = dict(identity="BI-ORDER", values=dict(region=region),
                        step="BP-RETURN#" + region, role="RR-AGENT")
            hit = self.trace(**args)["matches"]
            self.assertEqual(("PL-RETURN", "PD-"+code),
                             (hit["UC-"+code]["line"], hit["UC-"+code]["product"]))
            self.assertEqual(["UC-" + code], list(hit))
            self.assertEqual((args["step"], "SYS-" + code),
                             (hit["UC-" + code]["step"], hit["UC-" + code]["system"]))
            for field, value in [("step", "BP-RETURN#end"), ("role", "RR-WRONG"),
                                 ("values", dict(region="other"))]:
                self.assertFalse(self.trace(**{**args, field: value})["matches"])

    def test_candidate_only(self):
        self.scenario(selected=False)
        view = self.trace()
        self.assertFalse(view["matches"])
        self.assertFalse(view["candidates"])

    def test_step_role(self):
        self.fx.place([("RR", "RR-FOREIGN", "business", "business", None)],
                      extras={"RR-FOREIGN": dict(authority="受理", operation_scope="退货", data_scope="海外")})
        self.scenario(international_role="RR-FOREIGN")
        self.services()
        args = dict(identity="BI-ORDER", values={"region": "global"}, step="BP-RETURN#global")
        self.assertEqual(["UC-WORLD"], list(self.trace(role="RR-FOREIGN", **args)["matches"]))
        self.assertFalse(self.trace(role="RR-AGENT", **args)["matches"])

    def services(self, target="DC-RETURN"):
        self.fx.place([("TC", "TC-CACHE", "technical", "enterprise", None)])
        for root, code in [(self.home, "FF"), (self.away, "WORLD")]:
            self.fx.roots["system"] = root
            sc = "SC-" + code
            self.fx.place([("SC", sc, "application", "system", None)],
                          rels={sc: "- implements_to: " + target + "\n" + ("- implemented_by: AC-ETA\n" if code == "FF" else "")})
        self.fx.roots["system"] = self.home
        api = "APP-FF/MS-PARCEL/API-ETA"
        self.fx.place([r for r in base.federation.SAMPLES if r[0] in ("AC", "AS", "API")],
                      rels={"AC-ETA": "- implements_to: SC-FF\n- implements_to: APP-FF/MS-PARCEL\n",
                            "APP-FF/MS-PARCEL/AS-ETA": "- implements_to: APP-FF/MS-PARCEL\n- implements_to: AC-ETA\n- implemented_by: APP-FF/MS-PARCEL/API-ETA\n",
                            api: "- maps_to: UC-FF\n- implements_to: APP-FF/MS-PARCEL\n- implements_to: APP-FF/MS-PARCEL/AS-ETA\n"})
        for name, edge in [("UC-FF", "uses_to: AC-ETA"), ("AC-ETA", "used_by: UC-FF")]:
            cross(self.fx, name, edge)
        self.systems.append(self.fx.roots["application"] / "docs")

    def test_contributions_and_shared_capability(self):
        from modules.knowledge.federation.system_delivery import contributions, service_impact
        self.scenario()
        self.services()
        self.fx.place([("SC", "SC-SECOND", "application", "system", None),
                       ("AC", "AC-SECOND", "application", "system", "APP-FF/MS-PARCEL")],
                      rels={"SC-SECOND": "- implements_to: DC-RETURN\n",
                            "AC-SECOND": "- implements_to: APP-FF/MS-PARCEL\n- supports_to: SC-SECOND\n- supports_to: SC-FF\n"})
        cross(self.fx, "SC-SECOND", "uses_to: SC-WORLD")
        result = contributions(self.biz, self.systems, "DC-RETURN", "SYS-FF")
        self.assertEqual(["SC-FF", "SC-SECOND"], result["local"])
        self.assertEqual({"SYS-WORLD": ["SC-WORLD"]}, result["partners"])
        self.assertEqual({"AC-ETA", "AC-SECOND"},
                         set(service_impact(self.biz, self.systems, "SC-FF")["entries"]))
        self.assertEqual({"AC-SECOND": []},
                         service_impact(self.biz, self.systems, "SC-SECOND")["entries"])

    def test_shared_service_routes(self):
        from modules.knowledge.federation.system_delivery import execution_impact
        self.fx.place([("RR", "RR-FOREIGN", "business", "business", None)],
                      extras={"RR-FOREIGN": dict(authority="受理", operation_scope="退货", data_scope="海外")})
        self.scenario(international_role="RR-FOREIGN")
        self.services()
        self.systems.remove(self.away / "docs")
        ms = "APP-FF/MS-PARCEL"
        other = ms + "/API-GLOBAL"
        self.fx.place([("UC", "UC-GLOBAL", "product", "system", None),
                       ("API", other, "application", "application", ms)],
                      rels={"UC-GLOBAL": "- parent: FT-FF\n- implements_to: ACT-RETURN\n",
                            other: f"- implements_to: {ms}\n- implements_to: {ms}/AS-ETA\n- maps_to: UC-GLOBAL\n"},
                      extras={"UC-GLOBAL": dict(identity_contract="BI-ORDER", role="RR-FOREIGN",
                                               usage_scope="BP-RETURN#global", sc_ref="SC-FF",
                                               condition='{"region":"global"}')})
        cross(self.fx, "UC-GLOBAL", "uses_to: AC-ETA")
        cross(self.fx, "AC-ETA", "used_by: UC-GLOBAL")
        self.assertEqual({"UC-FF", "UC-GLOBAL"}, set(self.trace()["candidates"]))
        self.assertFalse(self.trace()["matches"])
        for region, role, uc, api in [("cn", "RR-AGENT", "UC-FF", ms + "/API-ETA"),
                                      ("global", "RR-FOREIGN", "UC-GLOBAL", other)]:
            result = self.trace(identity="BI-ORDER", values=dict(region=region),
                                role=role, step="BP-RETURN#" + region)
            self.assertEqual({"AC-ETA": [api]}, result["matches"][uc]["entries"])
            self.assertEqual([("SC-FF", uc, "ACT-RETURN")],
                             execution_impact(self.biz, self.systems, api))
        path = self.fx.paths["UC-FF"]
        path.write_text(path.read_text().replace("- uses_to: AC-ETA", ""))
        self.assertFalse(execution_impact(self.biz, self.systems, ms + "/API-ETA"))
        path = self.fx.paths[other]
        path.write_text(path.read_text().replace("- maps_to: UC-GLOBAL", ""))
        self.assertFalse(execution_impact(self.biz, self.systems, other))
        result = self.trace(identity="BI-ORDER", values=dict(region="global"),
                            role="RR-FOREIGN", step="BP-RETURN#global")
        self.assertEqual([], result["matches"]["UC-GLOBAL"]["entries"]["AC-ETA"])

    def test_execution(self):
        self.scenario()
        self.services()
        args = dict(identity="BI-ORDER", values=dict(region="cn"),
                    step="BP-RETURN#cn", role="RR-AGENT")
        view = self.trace(**args)
        self.assertFalse(view["gaps"])
        hit = view["matches"]["UC-FF"]
        self.assertEqual("SC-FF", hit["service"])
        self.assertEqual({"AC-ETA": ["APP-FF/MS-PARCEL/API-ETA"]}, hit["entries"])
        from modules.knowledge.federation.system_delivery import service_impact
        reverse = service_impact(self.biz, self.systems, "SC-FF")
        self.assertEqual(["UC-FF"], reverse["uses"])
        self.assertEqual(hit["entries"], reverse["entries"])
        self.fx.place([("SC", "SC-FF", "application", "system", None)],
                      rels={"SC-FF": "- implements_to: TC-CACHE\n"})
        view = self.trace(**args)
        self.assertFalse(view["matches"])
        self.assertIn("DC-RETURN", str(view["gaps"]))

    def test_boundaries(self):
        self.scenario()
        self.services()
        from modules.knowledge.federation.system_delivery import service_impact
        self.fx.place([("SC", "SC-REFRESH", "application", "system", None)],
                      rels={"SC-REFRESH": "- implements_to: TC-CACHE\n"})
        tech = service_impact(self.biz, self.systems, "SC-REFRESH")
        self.assertEqual(["TC-CACHE"], tech["contributions"])
        self.assertEqual([], tech["uses"])
        self.fx.place([("ACT", "ACT-RELEASE", "business", "business", None)],
                      extras={"ACT-RELEASE": dict(principal_dc="DC-RETURN",
                              responsible_role="RR-AGENT", independent_rule="BR-RETURN",
                              input="预占", output="可用库存", target="释放库存", outcome="已释放",
                              digital_limit="自动", object_actions='{"bo":"BO-ORDER","action":"释放"}')})
        bp = self.fx.paths["BP-RETURN"]
        bp.write_text(bp.read_text().replace("ACT-RETURN", "ACT-RELEASE"))
        for trigger, extra in [("time", {"sc_ref": "SC-FF"}), ("human", {"client_only": True})]:
            self.fx.place([("UC", "UC-RELEASE", "product", "system", None)],
                          rels={"UC-RELEASE": "- parent: FT-FF\n- implements_to: ACT-RELEASE\n"},
                          extras={"UC-RELEASE": dict(identity_contract="BI-ORDER", trigger=trigger,
                                  role="RR-AGENT", usage_scope="BP-RETURN#cn", **extra)})
            if trigger == "time":
                cross(self.fx, "UC-RELEASE", "uses_to: AC-ETA")
            view = self.trace(identity="BI-ORDER", values={"region": "cn"},
                              step="BP-RETURN#cn", role="RR-AGENT")
            self.assertFalse(view["gaps"])
            hit = view["matches"]["UC-RELEASE"]
            self.assertEqual(trigger, hit["trigger"])
            self.assertEqual(extra.get("sc_ref"), hit["service"])

    def test_archive(self):
        from modules.knowledge.ontology.model import frontmatter
        from modules.knowledge.ontology.model.profile import parse_ontology_profile, render_ontology_profile
        self.scenario()
        self.services()
        for key in ("UC-FF", "UC-WORLD", "PM-FF", "SYS-FF", "SC-FF", "AC-ETA"):
            path = self.fx.paths[key]
            text = path.read_text()
            match = frontmatter.FRONTMATTER_RE.match(text)
            path.write_text(render_ontology_profile(parse_ontology_profile(text)) + text[match.end():])
        hit = self.trace(identity="BI-ORDER", values={"region": "cn"},
                         step="BP-RETURN#cn", role="RR-AGENT")
        self.assertEqual("SC-FF", hit["matches"]["UC-FF"]["service"])
        self.assertEqual({"UC-FF", "UC-WORLD"}, set(self.trace()["candidates"]))

    def test_reverse_and_indirect(self):
        self.scenario()
        self.services()
        from modules.knowledge.federation.system_delivery import execution_impact
        for entry in ("AC-ETA", "APP-FF/MS-PARCEL/API-ETA"):
            self.assertEqual([("SC-FF", "UC-FF", "ACT-RETURN")],
                             execution_impact(self.biz, self.systems, entry))
        path = self.fx.paths["UC-FF"]
        path.write_text(path.read_text().replace("- implements_to: ACT-RETURN", ""))
        view = self.trace(identity="BI-ORDER", values={"region": "cn"},
                          step="BP-RETURN#cn", role="RR-AGENT")
        self.assertFalse(view["matches"])
        self.assertEqual(["SC-FF"], view["service_candidates"])
        self.assertTrue(view["gaps"])

    def test_ownership_errors(self):
        self.fx.place([("PD", "PD-FF", "product", "system", None),
                       ("PD", "PD-OTHER", "product", "system", None),
                       ("BS", "BS-LOGISTICS", "business", "enterprise", None),
                       ("SYS", "SYS-FF", "application", "system", None),
                       ("PM", "PM-FF", "product", "system", "PD-FF")],
                      rels={"SYS-FF": "- implements_to: PD-FF\n- implements_to: PD-OTHER\n",
                            "PM-FF": "- parent: SYS-FF\n"})
        for cli, run in self.fx.three_paths("system").items():
            with self.subTest(cli=cli):
                self.assertEqual(1, run.returncode)
                self.assertIn("主产品", run.stdout)
                self.assertIn("PM 必须唯一归属", run.stdout)

    def test_library_ambiguity(self):
        from modules.knowledge.federation.system_delivery import product_systems
        self.fx.place([("SYS", "SYS-SECOND", "application", "system", None)],
                      rels={"SYS-SECOND": "- implements_to: PD-FF\n"})
        with self.assertRaisesRegex(ValueError, "维护 SYS"):
            product_systems(self.biz, self.systems, "PD-FF")

    def test_clause_entry_routes(self):
        from modules.knowledge.federation import system_delivery
        self.scenario()
        self.services()
        self.fx.run(["git", "init", "-q", str(self.fx.roots["application"])]).check_returncode()
        ms = "APP-FF/MS-PARCEL"
        api, old, new = [ms + "/" + name for name in ("API-ETA", "AS-ETA", "AS-ALT")]
        self.fx.place([("AS", new, "application", "application", ms)],
                      rels={new: f"- implements_to: {ms}\n- implements_to: AC-ETA\n"})
        paths = self.fx.paths
        with paths["AC-ETA"].open("a") as doc:
            doc.write("\n| 条款 | 条件 | 可观察结果 |\n| --- | --- | --- |\n| C1 | A | 拒绝 |\n| C2 | B | 接受 |\n")
        for key, clause in [(old, "C1"), (new, "C2")]:
            with paths[key].open("a") as doc:
                doc.write(f"\n| 承担范围 | 执行与保障 |\n| --- | --- |\n| AC-ETA {clause} | 检查身份 |\n")

        def trace(clause):
            before = {p: p.read_bytes() for p in paths.values()}
            result = system_delivery.clause_impact(self.biz, self.systems, "AC-ETA", clause)
            self.assertEqual(before, {p: p.read_bytes() for p in paths.values()})
            return result

        original = paths[api].read_text()
        self.assertEqual([api], [r["api"] for r in trace("C1")["entries"]])
        paths[api].write_text(original.replace(old, new))
        self.assertEqual([], trace("C1")["entries"])
        self.assertEqual([api], [r["api"] for r in trace("C2")["entries"]])
        routes = original.replace("## 关系", f"## 关系\n\n- implements_to: {new}")
        routes += "\n| 路由依据 | 目标与结果 |\n| --- | --- |\n| case A | AS-ETA |\n| case B | AS-ALT |\n"
        paths[api].write_text(routes)
        self.assertEqual("UNVERIFIED", trace("C1")["status"])
        paths[api].write_text(routes + "| default | 隔离 |\n")
        self.assertEqual(["case B"], trace("C2")["entries"][0]["conditions"])
        self.assertEqual("隔离", trace("C1")["entries"][0]["unmatched"])
        self.assertEqual("UNVERIFIED", trace("C3")["status"])
        impact = system_delivery.service_impact(self.biz, self.systems, "SC-FF")
        self.assertEqual([api], impact["entries"]["AC-ETA"])
