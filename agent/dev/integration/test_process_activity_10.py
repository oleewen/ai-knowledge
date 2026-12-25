"""AC04 和 AC09，四层联邦中的流程与活动。"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_capability_extensions_07 as capabilities


class ProcessTests(unittest.TestCase):
    def dc(self):
        self.fx.place([("EC", "EC-SEAL", "business", "enterprise", "BD-ORDER")])
        self.fx.place([("DC", "DC-SEAL", "business", "business", None)],
                      rels={"DC-SEAL": "- maps_to: BD-ORDER\n- parent: EC-SEAL\n"})

    def setUp(self):
        capabilities.CapabilityTests.setUp(self)
        self.fx.place([("BS", "BS-LOGISTICS", "business", "enterprise", None),
                       ("PL", "PL-BASE", "product", "business", None),
                       ("PD", "PD-BASE", "product", "system", None),
                       ("SYS", "SYS-FF", "application", "system", None)],
                      rels={"PL-BASE": "- parent: BS-LOGISTICS\n",
                            "PD-BASE": "- parent: PL-BASE\n",
                            "SYS-FF": "- implements_to: PD-BASE\n"})
        self.put("BP-CHECK", steps=[dict(id="end", kind="terminate", outcome="完成")])
        self.put("BP-ORDER", steps=[
            dict(id="start", kind="parallel", next=["check", "pause"], join="merge"),
            dict(id="check", kind="call", bp="BP-CHECK", trigger="收单", input="申请",
                 output="意见", **{"return": "merge"}),
            dict(id="pause", kind="wait", condition="到件", next=["merge"]),
            dict(id="merge", kind="join", next=["retry"]),
            dict(id="retry", kind="loop", condition="重试", next=["start", "fail"]),
            dict(id="fail", kind="exception", condition="超时", next=["undo"]),
            dict(id="undo", kind="compensate", action="解锁", next=["stop"]),
            dict(id="stop", kind="terminate", outcome="异常终止")])
        self.put("SCN-ORDER", alternatives={"直邮": "BP-ORDER", "仓配": "BP-CHECK"})
        self.put("SCN-BATCH", composition=["BP-CHECK", "BP-ORDER"])

    def put(self, key, **fields):
        extra = {k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v
                 for k, v in fields.items()}
        self.fx.place([(key.split("-")[0], key, "product" if key.startswith("PL-") else "business",
                        "business", None)], extras={key: extra})

    def verify(self, problem=None):
        for cli, run in self.fx.three_paths("business").items():
            with self.subTest(cli=cli, problem=problem):
                if problem:
                    self.assertEqual(1, run.returncode)
                    self.assertIn(problem, run.stdout)
                else:
                    self.assertIn(run.returncode, (0, 2), run.stderr + run.stdout[-1200:])

    def query(self, scenario, mode):
        from modules.knowledge.federation.process_activity import replay
        return replay(self.root, scenario, mode)

    def test_routes(self):
        self.verify()
        self.assertEqual(["BP-CHECK"], self.query("SCN-ORDER", "仓配")["route"])
        self.assertEqual(["BP-CHECK", "BP-ORDER"], self.query("SCN-BATCH", "直邮")["route"])
        view = self.query("SCN-ORDER", "直邮")
        self.assertEqual(["BP-ORDER"], view["route"])
        steps = view["steps"]
        self.assertEqual("完成", steps["BP-CHECK#end"]["outcome"])
        self.assertEqual("merge", steps["BP-ORDER#check"]["return"])
        self.assertEqual("收单", steps["BP-ORDER#check"]["trigger"])
        self.assertEqual("merge", steps["BP-ORDER#start"]["join"])
        self.assertEqual("到件", steps["BP-ORDER#pause"]["condition"])
        self.assertIn("start", steps["BP-ORDER#retry"]["next"])
        self.assertEqual("异常终止", steps["BP-ORDER#stop"]["outcome"])
        self.assertNotIn("act", steps["BP-ORDER#start"])

    def test_cycle(self):
        self.put("BP-CHECK", steps=[dict(id="call", kind="call", bp="BP-ORDER",
                                         trigger="申请", input="单", output="结果",
                                         **{"return": "end"}),
                                    dict(id="end", kind="terminate", outcome="完成")])
        self.verify("循环归属")
        with self.assertRaisesRegex(ValueError, "循环归属"):
            self.query("SCN-ORDER", "直邮")

    def test_control(self):
        self.put("BP-CHECK", steps=[dict(id="x", kind="wait", next=["missing"])])
        self.verify("condition")
        self.put("BP-CHECK", steps=[dict(id="x", kind="wait", condition="到件", next=["missing"])])
        self.verify("missing")
        self.put("BP-CHECK", steps=[dict(id="x", kind="terminate", outcome="完成")]*2)
        self.verify("重复")

    def activity(self, **changes):
        self.put("RR-CLERK", authority="审批", operation_scope="用印", data_scope="本部门")
        self.put("BR-SEAL", policy="盖章前必须核对身份")
        fields = dict(principal_dc="DC-SEAL", responsible_role="RR-CLERK", input="申请",
                      output="凭据", target="审批用印", outcome="已盖章", digital_limit="允许人工",
                      object_actions={"bo": "BO-ORDER", "action": "盖章"}, independent_rule="BR-SEAL")
        self.put("ACT-SEAL", **{**fields, **changes})

    def flow(self, reverse=False, **changes):
        self.put("SCN-SEAL", composition=["BP-SEAL"])
        node = dict(kind="execute", act="ACT-SEAL", actor="张三", mode="manual",
                    condition="已授权", completion="盖章完成", **changes)
        steps = [dict(node, id="first", next=["again"]), dict(node, id="again", next=["end"]),
                 dict(id="end", kind="terminate", outcome="归档")]
        self.put("BP-SEAL", steps=steps[::-1] if reverse else steps)

    def test_reorder(self):
        self.activity()
        for reverse in (False, True):
            self.flow(reverse)
            steps = self.query("SCN-SEAL", "本地")["steps"]
            for key, target in (("first", "again"), ("again", "end")):
                node = steps["BP-SEAL#" + key]
                self.assertEqual([target], node["next"])
                self.assertEqual("ACT-SEAL", node["act"])
                self.assertEqual("RR-CLERK", node["responsible_role"])
                self.assertEqual("DC-SEAL", node["principal_dc"])
                self.assertEqual("盖章", node["object_actions"]["action"])
                self.assertEqual("已盖章", node["outcome"])
        self.verify()
        self.activity(principal_dc="DC-SEAL,DC-X")
        self.verify("principal_dc")

    def test_modes(self):
        import test_product_coverage_05 as product
        self.activity()
        self.fx.place([("BS", "BS-LOGISTICS", "business", "enterprise", None)])
        for key in ("PL-A", "PL-B"):
            self.put(key)
            self.fx.paths[key].write_text(product.entity(key, "Product Line", "PL", "- parent: BS-LOGISTICS\n"))
        auto = dict(actor="签章服务", mode="auto", selected_pl=["PL-B"])
        self.flow(candidate_pl=["PL-A", "PL-B"], mode_map={"线上": auto})
        for mode, actor, method, selected in (("本地", "张三", "manual", []),
                                               ("线上", "签章服务", "auto", ["PL-B"])):
            node = self.query("SCN-SEAL", mode)["steps"]["BP-SEAL#first"]
            self.assertEqual((actor, method, selected), (node["actor"], node["mode"], node["selected_pl"]))
            self.assertEqual("BR-SEAL", node["independent_rule"])
        from modules.knowledge.federation.process_activity import impact
        self.assertEqual([], impact(self.root, "PL-A", "线上"))
        self.assertEqual([], impact(self.root, "PL-B", "本地"))
        self.assertEqual({"BP-SEAL#first", "BP-SEAL#again"},
                         {row[1] for row in impact(self.root, "PL-B", "线上")})
        self.verify()
        self.flow(candidate_pl=["PL-A"], mode_map={"线上": auto})
        self.verify("selected_pl")

    def test_extensions(self):
        from modules.knowledge.federation.capability_extensions import declarations
        self.activity()
        self.flow()
        point = dict(id="approval", identity_contract="BI-ORDER", inputs=["request"], outputs=["seal"],
                     immutable_constraints=["BR-SEAL"], variable=["actor"], required=True,
                     selection_mode="exclusive")
        for host in ("BP-SEAL", "ACT-SEAL"):
            path = self.fx.paths[host]
            text = path.read_text()
            path.write_text(text.replace("  version:", "  extension_points: " +
                                         json.dumps([json.dumps(point)]) + "\n  version:"))
            binding = dict(extension_host=host, extension_point="approval", identity_condition={"region":"CN"},
                           inputs=["request"], outputs=["seal"], changes=["actor"], behavior_ref="ACT-ALT")
            self.put("ACT-ALT", independent_rule="BR-SEAL", extension_bindings=[binding])
            self.assertIn("ACT-ALT", declarations(self.root, host, "approval"))
            self.verify()
            self.put("ACT-ALT", independent_rule="BR-OTHER", extension_bindings=[binding])
            with self.assertRaisesRegex(ValueError, "强制 BR"):
                declarations(self.root, host, "approval")
            self.verify("强制 BR")

    def seal(self):
        self.put("BO-SEAL", main_definition_bs="BS-LOGISTICS", identity_fields="申请号",
                 states=[dict(id="pending"), dict(id="sealed")],
                 transitions=[{"id":"stamp", "from":"pending", "to":"sealed"}],
                 completion_rules="核验纸质凭据")
        self.activity(object_actions=dict(bo="BO-SEAL", action="盖章", transition="stamp"),
                      digital_limit="仅人工")
        self.put("SCN-SEAL", composition=["BP-SEAL"], trigger="提交申请", target="完成用印",
                 context="线下", expected_outcome="纸质凭据", success_criteria="加盖公章")
        self.put("BP-SEAL", steps=[
            dict(id="stamp", kind="execute", act="ACT-SEAL", actor="张三", mode="manual",
                 condition="已授权", completion="凭据已签收", next=["done"]),
            dict(id="done", kind="terminate", outcome="完成")])

    def test_manual(self):
        from modules.knowledge.federation.process_activity import impact
        self.seal()
        node = self.query("SCN-SEAL", "本地")["steps"]["BP-SEAL#stamp"]
        self.assertEqual([], node["selected_pl"])
        self.assertEqual("manual", node["mode"])
        self.assertEqual("sealed", node["transition"]["to"])
        for ref in ("BO-SEAL#stamp", "BR-SEAL", "ACT-SEAL"):
            self.assertEqual([("SCN-SEAL", "BP-SEAL#stamp", "ACT-SEAL", "BR-SEAL")],
                             impact(self.root, ref, "本地"))
        self.verify()

    def test_reopen(self):
        from modules.knowledge.ontology.model import frontmatter
        from modules.knowledge.ontology.model.profile import parse_ontology_profile, render_ontology_profile
        from modules.knowledge.federation.process_activity import impact
        self.seal()
        for key in ("SCN-SEAL", "BP-SEAL", "ACT-SEAL", "BO-SEAL", "RR-CLERK", "BR-SEAL"):
            path = self.fx.paths[key]
            text = path.read_text()
            match = frontmatter.FRONTMATTER_RE.match(text)
            profile = parse_ontology_profile(frontmatter.parse(match[1]))
            path.write_text(render_ontology_profile(profile) + text[match.end():])
        view = self.query("SCN-SEAL", "本地")
        self.assertEqual("纸质凭据", view["scenario"]["expected_outcome"])
        self.assertEqual("加盖公章", view["scenario"]["success_criteria"])
        self.assertEqual("张三", view["steps"]["BP-SEAL#stamp"]["actor"])
        self.assertEqual([("SCN-SEAL", "BP-SEAL#stamp", "ACT-SEAL", "BR-SEAL")],
                         impact(self.root, "BO-SEAL#stamp", "本地"))
        self.verify()

    def test_join(self):
        self.put("BP-CHECK", steps=[
            dict(id="fork", kind="parallel", next=["a", "b"], join="join"),
            dict(id="a", kind="wait", condition="已签字", next=["join"]),
            dict(id="b", kind="wait", condition="收到申请", next=["end"]),
            dict(id="join", kind="join", next=["end"]),
            dict(id="end", kind="terminate", outcome="归档")])
        with self.assertRaisesRegex(ValueError, "汇合"):
            self.query("SCN-ORDER", "仓配")

    def test_no_fallback(self):
        with self.assertRaisesRegex(ValueError, "无适用流程"):
            self.query("SCN-ORDER", "未登记")
        self.put("SCN-ORDER", alternatives={"直邮": "BP-ORDER"}, main_bp="BP-CHECK")
        with self.assertRaisesRegex(ValueError, "重复声明"):
            self.query("SCN-ORDER", "直邮")
