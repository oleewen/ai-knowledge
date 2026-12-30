"""09 只读走查身份与选用证据，实际执行始终待核实。"""
import unittest

from modules.knowledge.ontology.model.tests.test_business import row, solution
from modules.knowledge.ontology.model.tests.test_domains import check


def grant(ei, **fields):
    return dict(implementation=ei, condition="允许分配", authorized=True) | fields


def judgment(condition, result="match"):
    return dict(condition=condition, result=result)


def sample(**fields):
    return dict(local_id="DEC-ORDER", point="EP-STOCK", rule="BR-STOCK",
                business_time="2026-05-01T10:00:00+08:00", basis="订单 1 的报关单",
                bindings=[dict(dimension="market", value="跨境", source="报关单")],
                judgments=[judgment("允许分配"), judgment("标准库存")]) | fields


def trade(decision, **attrs):
    return solution("BS-TRADE", **(dict(identity="BI-BASE", decisions=[decision],
                                       integrations=[grant("EI-BASE", default=True)]) | attrs))


def stock(**position):
    slot = dict(local_id="POS-STOCK", extension_point="EP-STOCK", required=True,
                takeover="人工分配") | position
    return [
        row("BI-BASE", attrs=dict(version="bi1", transmission="shared",
                                  dimensions=["original_bs", "current_bs", "market"]),
            participants=["BS-TRADE"]),
        row("DC-STOCK", "BS-TRADE"), row("EP-STOCK", "DC-STOCK"),
        row("BP-BUY", "BS-TRADE", dict(activities=[slot])),
        row("BR-STOCK", "BS-TRADE", dict(version="r1")),
        row("EI-BASE", "BS-TRADE", dict(version="e1", applicability="标准库存"),
            implements=["EP-STOCK"]),
    ]


def decision(*rows, **options):
    return check(*rows, **options)["BS-TRADE"]["decisions"]["DEC-ORDER"]


class Identity(unittest.TestCase):
    def test_b13_missing_or_conflicting_identity_pauses_even_with_authorized_default(self):
        binding = sample()["bindings"][0]
        for bindings in ([], [binding, dict(binding, value="境内", source="收货地址")]):
            result = decision(trade(sample(bindings=bindings)), *stock())
            self.assertEqual("paused", result["status"])
            self.assertEqual(bindings, result["bindings"])
            self.assertNotIn("implementation", result)
            self.assertEqual("UNVERIFIED", result["execution"])

    def test_default_needs_complete_evidence_and_no_other_applicable_choice(self):
        special = row("EI-FAST", "BS-TRADE", dict(version="f1", applicability="保税仓"),
                      implements=["EP-STOCK"])
        grants = [grant("EI-BASE", default=True), grant("EI-FAST")]
        known = sample()["judgments"]
        for results, expected in (([], None), (["unknown"], None), (["conflict"], None),
                                  (["match", "no_match"], None), (["no_match"], "EI-BASE"),
                                  (["match"], "EI-FAST")):
            judgments = known + [judgment("保税仓", r) for r in results]
            for entries in (grants, grants[::-1]):
                result = decision(trade(sample(judgments=judgments), integrations=entries), *stock(), special)
                self.assertEqual("selected" if expected else "paused", result["status"])
                self.assertEqual(expected, result.get("implementation"))

    def test_only_explicit_no_match_can_skip_an_optional_position(self):
        for required, status in ((True, "blocked"), (False, "skipped")):
            for condition in ("允许分配", "标准库存"):
                evidence = [judgment(c, "no_match" if c == condition else "match")
                            for c in ("允许分配", "标准库存")]
                result = decision(trade(sample(judgments=evidence)), *stock(required=required))
                self.assertEqual(status, result["status"])
                self.assertNotIn("implementation", result)
            for missing in ([], [judgment("标准库存")]):
                result = decision(trade(sample(judgments=missing)), *stock(required=required))
                self.assertEqual("paused", result["status"])
            denied = trade(sample(), integrations=[grant("EI-BASE", default=True, authorized=False)])
            self.assertEqual("blocked", decision(denied, *stock(required=required))["status"])

    def test_exclusive_conflicts_and_denials_do_not_depend_on_declaration_order(self):
        other = row("EI-OTHER", "BS-TRADE", dict(version="e2", applicability="标准库存"),
                    implements=["EP-STOCK"])
        for default in (True, False):
            for authorized, status in ((True, "paused"), (False, "blocked")):
                entries = [grant("EI-BASE", default=default),
                           grant("EI-OTHER", default=default, authorized=authorized)]
                if not authorized:
                    entries.append(grant("EI-BASE", condition="条件不明"))
                for grants in (entries, entries[::-1]):
                    result = decision(trade(sample(), integrations=grants), other, *stock())
                    self.assertEqual(status, result["status"])
                    self.assertNotIn("implementation", result)

    def test_failed_choice_uses_position_takeover_instead_of_default(self):
        special = row("EI-FAST", "BS-TRADE", dict(version="f1", applicability="标准库存"),
                      implements=["EP-STOCK"])
        entries = [grant("EI-BASE", default=True), grant("EI-FAST")]
        failed = trade(sample(failed_implementation="EI-FAST"), integrations=entries)
        result = decision(failed, special, *stock())
        self.assertEqual(("takeover", "人工分配", "EI-FAST"),
                         (result["status"], result["takeover"], result["implementation"]))
        with self.assertRaisesRegex(ValueError, "失败"):
            decision(trade(sample(failed_implementation="EI-FAST")), special, *stock())

    def test_b14_inherit_switch_and_restore_keep_origin_separate_from_executor(self):
        rows = stock()
        rows[0]["relations"]["participants"] += ["BS-FULFILL", "BS-INVENTORY"]
        rows[1]["relations"]["open_to"] = ["BS-FULFILL"]
        delegate = dict(executor="BS-FULFILL", boundary="委托")
        inventory = dict(executor="BS-INVENTORY", boundary="库存分配")
        internal = dict(executor="BS-FULFILL", boundary="内部作业")
        back = dict(executor="BS-TRADE", boundary="返回交易")
        switch = dict(internal, action="switch", basis="履约接责")
        rows += [solution("BS-INVENTORY", identity="BI-BASE"),
                 solution("BS-FULFILL", identity="BI-BASE", integrations=[grant("EI-LOCAL")],
                          identity_policies=[dict(back, action="restore", basis="履约结束")]),
                 row("EI-LOCAL", "BS-FULFILL", dict(version="l1", applicability="标准库存"),
                     implements=["EP-STOCK"])]
        def walk(hops, policies):
            return decision(trade(sample(hops=hops), identity_policies=policies), *rows)

        path = [delegate, inventory]
        self.assertEqual("EI-BASE", walk(path, [switch])["implementation"])
        path += [internal, inventory]
        switched = walk(path, [switch, dict(switch, basis="仓内委托")])
        self.assertEqual("EI-LOCAL", switched["implementation"])
        self.assertEqual("BS-INVENTORY", switched["trace"][-1]["executor"])
        restored = walk([*path, back], [switch])
        self.assertEqual("EI-BASE", restored["implementation"])
        self.assertEqual(["BS-TRADE"] * 6, [hop["original_bs"] for hop in restored["trace"]])
        self.assertEqual(["BS-TRADE"] * 3 + ["BS-FULFILL"] * 2 + ["BS-TRADE"],
                         [hop["current_bs"] for hop in restored["trace"]])
        self.assertEqual(["履约接责"], restored["trace"][3]["basis"])
        conflict = dict(switch, action="inherit")
        for policies in ([switch, conflict], [conflict, switch]):
            self.assertEqual("paused", walk(path, policies)["status"])
        rows[0]["attributes"]["transmission"] = "local"
        with self.assertRaisesRegex(ValueError, "传递"):
            walk(path, [switch])

    def test_s33_replay_uses_historical_versions_but_rechecks_current_grant(self):
        previous = [trade(sample()), *stock()]
        current = stock()
        current[0]["attributes"]["version"] = "bi2"
        current[-2]["attributes"]["version"] = "r2"
        current[-1]["attributes"]["version"] = "e2"
        for authorized in (False, True):
            bs = solution("BS-TRADE", identity="BI-BASE",
                          integrations=[grant("EI-BASE", default=True, authorized=authorized)])
            graph = check(bs, *current, previous=previous)
            audit = graph["BS-TRADE"]["decision_history"]["DEC-ORDER"]
            self.assertEqual(("BI-BASE", "bi1", "EI-BASE", "e1", "BR-STOCK", "r1"),
                             tuple(audit[k] for k in ("identity", "identity_version", "implementation",
                                                      "implementation_version", "rule", "rule_version")))
            self.assertEqual("订单 1 的报关单", audit["basis"])
            self.assertEqual(sample()["bindings"], audit["bindings"])
            self.assertEqual("selected", audit["status"])
            self.assertEqual("recheck_required" if authorized else "blocked", audit["authorization"])
            self.assertEqual("UNVERIFIED", audit["execution"])

    def test_hidden_evidence_cannot_disclose_or_reselect_current_or_past_choices(self):
        rows = [trade(sample()), *stock()]
        graph = check(*rows, previous=rows)
        for hidden in ("BI-BASE", "EI-BASE", "DC-STOCK", "EP-STOCK", "BP-BUY", "BR-STOCK"):
            partial = check(*rows, previous=rows, visible=list(graph.keys() - {hidden}))
            self.assertNotIn(hidden, str(partial))
            self.assertNotIn("报关单", str(partial))
            self.assertNotIn("decisions", partial["BS-TRADE"])
            self.assertNotIn("decision_history", partial["BS-TRADE"])

    def test_bi_contract_and_position_are_checked_before_selection(self):
        for field in ("original_bs", "current_bs"):
            rows = stock()
            rows[0]["attributes"]["dimensions"].remove(field)
            with self.assertRaisesRegex(ValueError, "BI-BASE.*维度"):
                decision(trade(sample()), *rows)
        rows = stock()
        rows[0]["relations"]["participants"] = ["BS-OTHER"]
        with self.assertRaisesRegex(ValueError, "BS-TRADE.*授权"):
            decision(trade(sample()), *rows, solution("BS-OTHER"))
        for dimension in ("original_bs", "current_bs", "unknown"):
            forged = dict(dimension=dimension, value="BS-OTHER", source="请求")
            with self.assertRaisesRegex(ValueError, "维度"):
                decision(trade(sample(bindings=[*sample()["bindings"], forged])), *stock())
        rows = stock()
        del rows[3]["attributes"]["activities"][0]["required"]
        with self.assertRaisesRegex(ValueError, "POS-STOCK"):
            decision(trade(sample()), *rows)
        with self.assertRaisesRegex(ValueError, "时间"):
            decision(trade(sample(business_time="昨天")), *stock())

    def test_absent_integration_evidence_is_not_explicit_no_match(self):
        missing = solution("BS-TRADE", identity="BI-BASE", decisions=[sample()])
        self.assertEqual("paused", decision(missing, *stock(required=False))["status"])
        empty = trade(sample(), integrations=[])
        self.assertEqual("skipped", decision(empty, *stock(required=False))["status"])
        self.assertEqual("blocked", decision(empty, *stock())["status"])
