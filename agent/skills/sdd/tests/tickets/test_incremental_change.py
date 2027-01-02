import json
import unittest

from execution import test_ownership
from tickets import test_publish
from tickets import test_tickets


class IncrementalChange(unittest.TestCase):
    setUp = test_ownership.Ownership.setUp
    ticket = test_ownership.Ownership.ticket
    invoke = test_ownership.Ownership.invoke
    call = test_ownership.Ownership.call

    migration = test_publish.Replay.migration

    def refund(self):
        from scripts.lib.publish import render

        rows = test_publish.Replay.business(self)["tickets"]
        for row in rows:
            name, body = render(row)
            (self.feature / "issues" / name).write_text(body)
        self.ticket("03", ["2"])
        self.ticket("04")
        return rows

    def test_b13_filter_sections_and_shared_consumers(self):
        from scripts.lib.change import preview

        self.refund()
        old = {"状态机": "待审", "幂等": "订单号"}
        change = dict(source="退款", before=old, after=dict(old, 幂等="流水号"), shared={})
        self.assertEqual(preview(self.feature, change)["pause"], ["1"])
        change["after"] = dict(old, 幂等=" ")
        change["decisions"] = {"1": ["unaffected", "字段无关",
                                     {"status": "verified", "evidence": "回放通过"}]}
        self.assertEqual(preview(self.feature, change)["unknown"], ["1"])
        change["after"] = old
        change.pop("decisions")
        change["shared"] = {"C01": ["v2", "v3"]}
        result = preview(self.feature, change)
        self.assertEqual(set(result["pause"]), {"1", "2", "03"})
        self.assertEqual(set(result["unknown"]), {"1", "2", "03"})
        self.assertEqual(result["candidates"]["2"], ["C01"])

    def test_b13_compatible_consumer_and_required_group(self):
        from scripts.lib.change import preview, revise, versions
        from scripts.lib.publish import render
        from scripts.lib.tickets import parse_ticket

        rows = self.refund()
        self.token = self.call(*self.acquire)["token"]
        first = self.feature / "issues" / render(rows[0])[0]
        original = first.read_bytes()
        revision = dict(source="退款", before={}, after={}, shared={"C01": ["v2", "v3"]},
                        versions=["v3", "v4"], authorization="D187", reviewer="审核人",
                        diff="新增审核字段", decisions={
                            "1": ["unaffected", "申请无此字段", ""],
                            "2": ["rework", "审核增加字段", "接口差异"],
                            "03": ["reverify", "查询返回值", "查询用例"]})
        drafts = {}
        for row in rows:
            row["snapshot"].update(version="v4", shared={"C01": "v3"})
            row["outcome"] = row["outcome"].replace("v2 仅待审可通过", "v3 审核需签名")
            drafts[row["id"]] = render(row)[1].encode()

        def apply(batch):
            (self.feature / "design.md").write_text("SDD-Revision " + json.dumps(revision) + "\n")
            revise(self.feature, batch, versions(self.feature), self.token, revision=revision)

        self.assertIn("1", preview(self.feature, revision)["unknown"])
        with self.assertRaises(ValueError):
            apply({"2": drafts["2"]})
        for reason, proof in (
                ("兼容性未知", "待验证"),
                ("申请无此字段", "旧申请回放通过"),
                ("申请无此字段", {"status": "pending", "evidence": "回放记录"}),
                ("申请无此字段", {"status": "verified", "evidence": " "})):
            with self.subTest(proof=proof):
                revision["decisions"]["1"] = ["unaffected", reason, proof]
                self.assertIn("1", preview(self.feature, revision)["unknown"])
                with self.assertRaises(ValueError):
                    apply({"2": drafts["2"]})
        revision["decisions"]["1"] = [
            "unaffected", "申请无此字段", {"status": "verified", "evidence": "旧申请回放通过"}]
        example = "~~~md\nSDD-Revision " + json.dumps(revision) + "\n~~~"
        (self.feature / "design.md").write_text(example)
        with self.assertRaises(ValueError):
            revise(self.feature, {"2": drafts["2"]}, versions(self.feature), self.token,
                   revision=revision)
        apply({"2": drafts["2"]})
        self.assertEqual(first.read_bytes(), original)
        self.assertEqual(parse_ticket(self.feature / "issues" / render(rows[1])[0]).snapshot,
                         rows[1]["snapshot"])

    def test_b13_common_required_field_is_all_or_none_before_writing(self):
        from scripts.lib.change import revise, versions
        from scripts.lib.publish import render
        from scripts.lib.tickets import parse_ticket

        rows = self.refund()
        self.token = self.call(*self.acquire)["token"]
        revision = dict(source="退款", before={}, after={}, shared={"C01": ["v2", "v3"]},
                        versions=["v3", "v4"], authorization="D187", reviewer="评审人",
                        diff="共同必填", decisions={
                            "1": ["rework", "申请必填", "请求样例"],
                            "2": ["rework", "审核必填", "请求样例"],
                            "03": ["reverify", "查询", "回归清单"]})
        (self.feature / "design.md").write_text("SDD-Revision " + json.dumps(revision))
        before = versions(self.feature)
        for row in rows:
            row["snapshot"].update(version="v4", shared={"C01": "v3"})
            row["outcome"] = row["outcome"].replace("v2 仅待审可通过", "v3 签名必填")
        first, second = [render(row)[1].encode() for row in rows]
        bad = render(dict(rows[1], outcome=rows[1]["outcome"].replace("必填", "可选")))[1]
        for batch in ({"1": first}, {"1": first, "2": bad.encode()}):
            with self.assertRaises(ValueError):
                revise(self.feature, batch, before, self.token, revision=revision)
            self.assertEqual(versions(self.feature), before)
        revise(self.feature, {"1": first, "2": second}, before, self.token, revision=revision)
        for row in rows:
            path = self.feature / "issues" / render(row)[0]
            self.assertEqual(parse_ticket(path).snapshot["shared"], {"C01": "v3"})

    def test_b13_unknown_shared_baseline_blocks_only_its_chain(self):
        from scripts.lib.change import preview

        self.refund()
        revision = dict(source="退款", before={}, after={}, shared={"C01": ["v1", "v3"]},
                        decisions={k: ["unaffected", "字段未用",
                                       {"status": "verified", "evidence": "回放通过"}]
                                   for k in ("1", "2", "03")})
        result = preview(self.feature, revision)
        self.assertEqual(set(result["unknown"]), {"1", "2", "03"})
        self.assertEqual(result["unaffected"], [])

    def test_pause_only_consumers_and_require_a_reason_for_each_result(self):
        from scripts.lib.change import plan

        for key, deps in {"01": [], "02": ["01"], "03": ["02"], "04": []}.items():
            path = self.ticket(key, deps)
            path.write_text(path.read_text().replace("pending", "resolved"))
        decisions = {"01": ("rework", "退款范围扩大"), "02": ("reverify", "复测退款查询"),
                     "03": ("unaffected", "仅展示订单号")}
        result = plan(self.feature, ["01"], decisions)
        self.assertEqual(result["pause"], ["01", "02", "03"])
        self.assertEqual(result["reopen"], ["01"])
        self.assertEqual(result["reverify"], ["02"])
        self.assertEqual(result["unaffected"], ["03"])
        for invalid in ({}, dict(decisions, **{"03": ("unaffected", " ")})):
            with self.assertRaises(ValueError):
                plan(self.feature, ["01"], invalid)

    def test_revision_preserves_decision_history(self):
        from scripts.lib.change import revise, versions

        path = self.ticket()
        body = path.read_text()
        history = "## Decisions\n- 仅原路退款\n"
        path.write_text(body + history)
        self.token = self.call(*self.acquire)["token"]
        before = versions(self.feature)
        for section in ("", history.replace("原路", "现金")):
            with self.subTest(section=section), self.assertRaisesRegex(ValueError, "Decisions"):
                revise(self.feature, {"01": (body + section).encode()}, before, self.token)
            self.assertEqual(versions(self.feature), before)
        draft = body.replace("Ship", "Refund") + history + "- 增加金额校验\n"
        revise(self.feature, {"01": draft.encode()}, before, self.token)
        self.assertEqual(path.read_text(), draft)

    def test_revise_after_release_then_reclaim(self):
        from scripts.lib.change import plan, revise, versions
        from scripts.lib.publish import render
        from scripts.lib.tickets import parse_ticket
        from scripts.api import requirements_digest

        def draft(version):
            source = dict(unit="U01", source="spec.md", version=version,
                          requirement=version, design="退款", shared={})
            return render(dict(id="01", slug="refund", type="task", blocked_by=[],
                               title="退款", outcome=version, criteria=[version],
                               verification="检查金额", snapshot=source))[1].encode()

        path = self.feature / "issues/01-refund.md"
        path.write_bytes(draft("部分"))
        other = self.ticket("02")
        self.token = self.call(*self.acquire)["token"]
        claim = ["claim", self.feature, "01", "--worker", "w", "--base", "abc"]
        self.call(*claim, *test_ownership.version(path))
        self.assertEqual(plan(self.feature, ["01"])["release"], ["01"])
        candidate = {"01": draft("全部")}
        with self.assertRaises(ValueError):
            revise(self.feature, candidate, versions(self.feature), self.token)
        self.call("update", self.feature, "01", "--worker", "w", "--from", "claimed",
                  "--to", "pending", "--reason", "退款范围变化，已保全差异",
                  *test_ownership.version(path))
        before = versions(self.feature)
        other.write_text(other.read_text().replace("Ship", "用户修改"))
        preserved = other.read_bytes()
        original = path.read_bytes()
        for expected, token in [(before, self.token), (versions(self.feature), "wrong")]:
            with self.assertRaises(ValueError):
                revise(self.feature, candidate, expected, token)
            self.assertEqual(original, path.read_bytes())
        revise(self.feature, candidate, versions(self.feature), self.token)
        self.assertEqual(parse_ticket(path).snapshot["requirement"], "全部")
        self.assertIn("已保全差异", parse_ticket(path).header["reason"])
        # Rehearse a scoped rollback and reapply on the isolated copy.
        revise(self.feature, {"01": original}, versions(self.feature), self.token)
        self.assertEqual(path.read_bytes(), original)
        revise(self.feature, candidate, versions(self.feature), self.token)
        self.call(*claim, *test_ownership.version(path))
        self.assertEqual(parse_ticket(path).header["claim"]["requirements_digest"],
                         requirements_digest(self.feature, "01"))
        self.assertEqual(preserved, other.read_bytes())


class AppendIndependent(unittest.TestCase):
    setUp = test_tickets.Tickets.setUp
    ticket = test_tickets.Tickets.ticket
    write = test_tickets.Tickets.write
    record = test_tickets.Tickets.record
    publish = test_publish.Replay.publish
    digest = test_publish.Replay.digest
    run_plan = test_publish.Replay.run_plan

    def test_original_result_survives_publication(self):
        from scripts.api import acceptance_errors, requirements_digest

        path, record = self.record("01")
        before = path.read_bytes()
        result = self.publish([dict(id="02", slug="audit", type="task", blocked_by=[],
                                    title="审计", outcome="可查询", criteria=["返回记录"],
                                    verification="查询订单")])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(requirements_digest(self.feature, "01"), record["requirements"])
        self.assertEqual(acceptance_errors(self.feature, "01", context=self.context), [])
