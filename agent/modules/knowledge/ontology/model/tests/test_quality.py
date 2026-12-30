"""11 只读核对数据治理与质量证据，静态声明不能证明授权或运行结果。"""
from copy import deepcopy
import unittest

from modules.knowledge.ontology.model.tests.test_business import row, solution
from modules.knowledge.ontology.model.tests.test_delivery import entity, services
from modules.knowledge.ontology.model.tests.test_domains import check
from modules.knowledge.ontology.model.tests.test_product import validate


class DataGovernance(unittest.TestCase):
    def test_dictionary_comes_only_from_bo_fields_and_resolves_local_standards(self):
        money = dict(local_id="STD-MONEY", meaning="人民币金额", enterprise_standard="集团金额规范")
        amount = dict(local_id="F-AMOUNT", name="实付金额", standard="BS-A/STD-MONEY",
                      calculation="应付减优惠", constraints=["不得为负"])
        order = row("BO-ORDER", "BS-A", dict(fields=[amount]))
        rows = [solution(data_standards=[money]), order, solution("BS-B", data_standards=[money])]
        before = deepcopy(rows)
        graph = check(*reversed(rows))
        self.assertEqual({"BO-ORDER/F-AMOUNT": amount}, graph["BS-A"]["data_dictionary"])
        self.assertEqual({"STD-MONEY": money}, graph["BS-A"]["data_standards"])
        self.assertNotIn("STD-MONEY", graph)
        self.assertEqual(before, rows)
        self.assertFalse(check(*rows, visible=["BS-A"])["BS-A"]["data_dictionary"])
        amount["name"] = "订单实付金额"
        self.assertEqual("订单实付金额", check(*rows)["BS-A"]["data_dictionary"]["BO-ORDER/F-AMOUNT"]["name"])
        for bad in ("BS-B/STD-MONEY", "BS-A/STD-MISSING", "STD-MONEY"):
            amount["standard"] = bad
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "BO-ORDER"):
                check(*rows)
        with self.assertRaises(ValueError):
            check(solution(data_dictionary={}))


def policy(field, role, rule, **limits):
    return dict(field=field, owner="数据责任人", classification="受限", masking="仅末四位",
                protection="加密存储", role=role, rule=rule, **limits)


def projection():
    source = dict(local_id="F-PHONE", name="收件电话")
    local = dict(local_id="F-CONTACT", name="联系号码", source="BO-SHIP/F-PHONE")
    upstream = policy("BO-SHIP/F-PHONE", "RR-SHIP", "BR-SHIP", purposes=["联系", "核实"],
                      recipients=["BS-A"], reshare=False)
    use = policy("BO-ORDER/F-CONTACT", "RR-AGENT", "BR-VERIFY", purposes=["核实"],
                 recipients=["BS-A"], reshare=False)
    return [solution(data_sharing=[use]), solution("BS-B", data_sharing=[upstream]), solution("BS-C"),
            row("BO-SHIP", "BS-B", dict(fields=[source])), row("BO-ORDER", "BS-A", dict(fields=[local])),
            row("RR-SHIP", "BS-B"), row("BR-SHIP", "BS-B"),
            row("RR-AGENT", "BS-A"), row("BR-VERIFY", "BS-A")]


class Sharing(unittest.TestCase):
    def test_b17_projection_can_narrow_but_never_grants_new_purposes_or_resharing(self):
        rows = projection()
        graph = check(*reversed(rows))
        self.assertIn(("source", "BO-ORDER"), graph["BO-SHIP"]["incoming"])
        field = "BO-ORDER/F-CONTACT"
        self.assertEqual("BO-SHIP/F-PHONE", graph["BS-A"]["data_dictionary"][field]["source"])
        sharing = graph["BS-A"]["data_sharing"][field]
        self.assertEqual(["核实"], sharing["purposes"])
        self.assertEqual("UNVERIFIED", sharing["actual_permission"])
        self.assertEqual(0, validate(rows)[0])
        policies = entity(rows, "BS-A")["attributes"]["data_sharing"]
        original = policies[0]
        for patch in (dict(purposes=["营销"]), dict(recipients=["BS-A", "BS-C"]), dict(reshare=True)):
            policies[0] = original | patch
            with self.subTest(patch=patch), self.assertRaisesRegex(ValueError, "BO-ORDER/F-CONTACT.*来源"):
                check(*rows)
        code, report = validate(rows)
        self.assertEqual(1, code)
        self.assertRegex(report["checks"][0]["evidence"], "BO-ORDER/F-CONTACT.*来源")

    def test_role_and_rule_each_limit_the_same_field_even_when_the_source_allows_use(self):
        rows = projection()
        ref = "BO-ORDER/F-CONTACT"
        access = dict(field=ref, purposes=["核实"], recipients=["BS-A"], reshare=False)
        role = entity(rows, "RR-AGENT")
        rule = entity(rows, "BR-VERIFY")
        role["attributes"] = dict(data_access=[access])
        rule["attributes"] = dict(data_access=[access], condition="已接到本人申请")
        graph = check(*rows)
        self.assertIn(("field", "RR-AGENT"), graph["BO-ORDER"]["incoming"])
        self.assertEqual("已接到本人申请", graph["BR-VERIFY"]["condition"])
        for actor in (role, rule):
            for limits in ([], [dict(access, purposes=["联系"])], [dict(access, recipients=["BS-C"])]):
                actor["attributes"]["data_access"] = limits
                with self.subTest(actor=actor), self.assertRaisesRegex(ValueError, f"{ref}.*{actor['local_id']}"):
                    check(*rows)
            actor["attributes"]["data_access"] = [access]
        for patch in (dict(role="RR-SHIP"), dict(rule="BR-SHIP"), dict(field="BO-SHIP/F-PHONE")):
            use = rows[0]["attributes"]["data_sharing"][0]
            with self.subTest(patch=patch), self.assertRaisesRegex(ValueError, "跨方案"):
                check(solution(data_sharing=[use | patch]), *rows[1:])


class Quality(unittest.TestCase):
    def test_b18_local_tests_do_not_prove_end_to_end_quality(self):
        rows = services()
        req = dict(local_id="NFR-TIME", activity="ACT-CANCEL", condition="正常流量",
                   scope="端到端", start="提交申请", end="退款到账", target="示例目标 1 小时内",
                   measurement="按申请号关联两端时间戳", acceptance="全量样本报告")
        entity(rows, "BS-A")["attributes"]["nfrs"] = [req]
        rows.append(row("ACT-CANCEL", "BS-A"))
        design = dict(local_id="DES-ORDER", requirement="BS-A/NFR-TIME", responsibility="提交退款请求")
        entity(rows, "SYS-A")["attributes"] = dict(nfr_designs=[design])
        proof = dict(design="SYS-A/DES-ORDER", evidence="订单应用实现", local_tests=["请求耗时测试通过"])
        entity(rows, "AS-A")["attributes"] = dict(nfr_implementations=[proof])
        graph = check(*reversed(rows))
        report = graph["BS-A"]["nfrs"]["NFR-TIME"]
        self.assertEqual(req, report["requirement"])
        self.assertEqual({"SYS-A/DES-ORDER": design}, report["design"])
        self.assertEqual({"APP-A/MS-A/AS-A": [proof]}, report["implementation"])
        self.assertEqual("UNVERIFIED", report["runtime"])
        self.assertEqual("UNVERIFIED", report["end_to_end"])
        self.assertIn(("requirement", "SYS-A"), graph["BS-A"]["incoming"])
        self.assertIn(("design", "APP-A/MS-A/AS-A"), graph["SYS-A"]["incoming"])
        for hidden in ("SYS-A", "APP-A", "APP-A/MS-A", "APP-A/MS-A/AS-A"):
            partial = check(*rows, visible=list(graph.keys() - {hidden}))
            result = partial["BS-A"]["nfrs"]["NFR-TIME"]
            self.assertNotIn(hidden, str(result))
            self.assertEqual("UNVERIFIED", result["implementation"])
            self.assertEqual("UNVERIFIED", result["runtime"])
            if hidden == "SYS-A":
                self.assertEqual("UNVERIFIED", result["design"])
        for bad in ([req, req], [dict(req, runtime="PASS")], [dict(req, activity="BS-A")],
                    *[{k: v for k, v in req.items() if k != name} for name in req]):
            rows[0]["attributes"]["nfrs"] = bad
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check(*rows)

    def test_quality_and_lifecycle_reference_local_fields_and_visible_rules(self):
        ref = "BO-ORDER/F-CONTACT"
        quality = dict(field=ref, rule="BR-VERIFY", scope="已核实记录", metric="号码有效率",
                       frequency="每天", exception="转人工")
        lifecycle = dict(field=ref, archive="归档申请", retention="按授权期限", destruction="到期审批销毁",
                         exceptions="争议冻结")
        rows = projection()
        attrs = rows[0]["attributes"]
        attrs.update(data_quality=[quality], data_lifecycle=[lifecycle])
        graph = check(*rows)
        self.assertEqual([quality], graph["BS-A"]["data_quality"])
        self.assertEqual([lifecycle], graph["BS-A"]["data_lifecycle"])
        partial = check(*rows, visible=list(graph.keys() - {"BR-VERIFY", "BO-SHIP"}))
        self.assertNotIn("BR-VERIFY", str(partial))
        self.assertNotIn("BO-SHIP", str(partial))
        self.assertEqual([], partial["BS-A"]["data_quality"])
        for name in ("data_quality", "data_lifecycle"):
            for field in ("BO-ORDER/F-MISSING", "BO-SHIP/F-PHONE"):
                attrs[name][0]["field"] = field
                with self.subTest(name=name, field=field), self.assertRaises(ValueError):
                    check(*rows)
            attrs[name][0]["field"] = ref

    def test_projection_cannot_bypass_source_through_an_intermediate_field(self):
        rows = projection()
        source = rows[1]["attributes"]["data_sharing"][0]
        source["recipients"].append("BS-C")
        local = entity(rows, "BO-ORDER")["attributes"]["fields"][0]
        middle = dict(local_id="F-COPY", name="副本", source=local["source"])
        rows.append(row("BO-COPY", "BS-A", dict(fields=[middle])))
        local["source"] = "BO-COPY/F-COPY"
        use = rows[0]["attributes"]["data_sharing"][0]
        use["recipients"] = ["BS-C"]
        with self.assertRaisesRegex(ValueError, "BO-ORDER/F-CONTACT.*来源"):
            check(*rows)
        use["recipients"] = ["BS-A"]
        graph = check(*rows)
        partial = check(*rows, visible=list(graph.keys() - {"BO-SHIP"}))
        self.assertFalse(partial["BS-A"]["data_sharing"])
        middle["source"] = "BO-ORDER/F-CONTACT"
        with self.assertRaisesRegex(ValueError, "来源.*环"):
            check(*rows)
