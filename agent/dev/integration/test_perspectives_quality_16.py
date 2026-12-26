"""AC09 / AC16 四层联邦五视角与质量分担。"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_process_activity_10 as process


class QualityTests(unittest.TestCase):
    fixture = process.ProcessTests
    put = fixture.put
    dc = fixture.dc
    activity = fixture.activity
    verify = fixture.verify

    def setUp(self):
        self.fixture.setUp(self)
        self.fixture.seal(self)

    def view(self, **topic):
        from modules.knowledge.federation.perspectives_quality import perspectives
        self.put("SCN-SEAL", composition=["BP-SEAL"], quality_requirements=topic)
        return perspectives(self.root, "SCN-SEAL", "本地")

    def test_manual(self):
        scope = dict(business=dict(covered="用印规程"), product=dict(exempt="仅纸质"),
                     application=dict(exempt="禁止自动化"), data=dict(covered="档案制度", gap="销毁"),
                     technical=dict(gap="审计要求"))
        self.put("BO-SEAL", main_definition_bs="BS-LOGISTICS", identity_fields="申请号",
                 owner_org="档案室", states=[dict(id="pending"), dict(id="sealed")],
                 transitions=[{"id":"stamp", "from":"pending", "to":"sealed"}],
                 completion_rules="核验纸质凭据")
        result = self.view(perspectives=scope)
        self.verify()
        self.assertEqual(dict(business="已覆盖", product="有据不适用", application="有据不适用",
                              data="部分覆盖", technical="待建设"), result["states"])
        self.assertEqual("档案室", result["owners"]["BO-SEAL"])
        self.assertEqual((0, "无需承接", "已承接"),
                         (result["digital"], result["system"], result["responsibility"]))
        scope.update(data=dict(covered="档案管理制度"), technical=dict(covered="审计规程"))
        self.assertEqual("已覆盖", self.view(perspectives=scope)["knowledge"])
        scope["technical"] = dict(exempt="")
        self.assertEqual("待核实", self.view(perspectives=scope)["states"]["technical"])

    def test_sources(self):
        self.activity()
        self.put("BO-ORDER", main_definition_bs="BS-LOGISTICS", attributes=[dict(id="amount", meaning="金额")])
        for key in ("PL-A", "PL-B"):
            self.put(key, main_definition_bs="BS-LOGISTICS", supply_mode="self_built")
        self.put("BP-SEAL", steps=[
            dict(id="sign", kind="execute", actor="签章服务", act="ACT-SEAL", mode="auto",
                 candidate_pl=["PL-A", "PL-B"], selected_pl=["PL-B"], takeover="张三",
                 condition="已授权", completion="已盖章", next=["end"]),
            dict(id="end", kind="terminate", outcome="完成")])
        result = self.view()
        self.assertEqual({"PL-A", "PL-B", "PL-BASE"}, set(result["products"]))
        step = result["execution"]["BP-SEAL#sign"]
        self.assertEqual(("签章服务", ["PL-B"], "张三"), (step["actor"], step["selected_pl"], step["takeover"]))
        self.assertEqual("金额", result["dictionary"]["BO-ORDER"][0]["meaning"])
        self.put("BO-ORDER", main_definition_bs="BS-LOGISTICS", attributes=[dict(id="amount", meaning="含税金额")])
        self.assertEqual("含税金额", self.view()["dictionary"]["BO-ORDER"][0]["meaning"])

    def test_quality(self):
        from modules.knowledge.federation.perspectives_quality import quality
        ref = "SCN-ORDER#dispatch"
        requirement = dict(local_id="dispatch", condition="支付成功", start="支付", end="启动履约",
                           target=60, measure="秒", basis="履约承诺", parts=["通知", "调度"])
        for key, part in (("SYS-PAY", "通知"), ("SYS-FF", "调度")):
            share = dict(ref=ref, part=part, claim="达标", dependency="支付回执")
            product = "PD-PAY" if key == "SYS-PAY" else "PD-BASE"
            self.fx.place([("SYS", key, "application", "system", None),
                           ("PD", product, "product", "system", None)],
                          rels={key: "- implements_to: " + product + "\n",
                                product: "- parent: PL-BASE\n"},
                          extras={key: dict(quality_requirements=json.dumps(dict(shares=[share])))})

        def assess(**extra):
            self.put("SCN-ORDER", composition=["BP-CHECK"],
                     quality_requirements=dict(nfr=[dict(requirement, **extra)]))
            return quality(self.root, ref, consumers=[self.fx.roots["system"] / "docs"])

        result = assess()
        for layer in ("business", "system"):
            for run in self.fx.three_paths(layer).values():
                self.assertIn(run.returncode, (0, 2), run.stdout[-1400:])
        self.assertEqual({"SYS-PAY": "通知", "SYS-FF": "调度"},
                         {row["system"]: row["part"] for row in result["contributions"]})
        self.assertEqual(("已承接", "待核实"), (result["responsibility_coverage"], result["conformity"]))
        self.assertEqual("待核实", assess(measured=75)["conformity"])
        result = assess(measured=75, end_to_end_evidence="全链路报告")
        self.assertEqual(("已承接", "不符合"), (result["responsibility_coverage"], result["conformity"]))
        self.assertEqual("符合", assess(measured=60, end_to_end_evidence="复测")["conformity"])
        self.assertEqual("待核实", quality(self.root, ref)["responsibility_coverage"])
        with self.assertRaisesRegex(ValueError, "实测"):
            assess(measured=True, end_to_end_evidence="无效")
