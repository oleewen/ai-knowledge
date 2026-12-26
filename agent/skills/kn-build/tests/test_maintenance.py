"""Public maintenance in isolated Git repositories."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / "scripts/maintain.py"


def repository(root):
    (root / "src").mkdir(parents=True)
    (root / "src/order.py").write_text(str(root.name))
    for args in (["init", "-q", "-b", "main"], ["add", "-f", "src"],
                 ["-c", "user.name=T", "-c", "user.email=t@example.org",
                  "commit", "-qm", "source"]):
        subprocess.run(["git", *args], cwd=root, check=True)
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()


class Maintenance(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "orders"
        self.head = repository(self.root)
        self.plan = dict(app="APP-ORDER", boundary="订单单体", deployment="单进程",
                         services=[dict(id="APP-ORDER/MS-ORDER", duty="买家订单",
                                        evidence="src/order.py")],
                         sources=[dict(repo=".", scope="src", branch="main")])
        self.file = self.root.parent / "plan.json"

    def cli(self, *args, code=0):
        if not self.file.exists() or json.loads(self.file.read_bytes()) != self.plan:
            self.file.write_text(json.dumps(self.plan))
        result = subprocess.run([sys.executable, CLI, *args, "--root", self.root],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def initialize(self):
        args = ("init", "--plan", self.file)
        preview = self.cli(*args)
        return self.cli(*args, "--apply", preview["token"])

    def test_local_registration(self):
        target = self.root / ".application-knowledge/APP-ORDER.json"
        preview = self.cli("init", "--plan", self.file)
        self.assertFalse(target.exists())
        self.assertEqual(preview["sources"][0]["commit"], self.head)
        self.assertEqual(preview["context"]["services"][0]["id"], "APP-ORDER/MS-ORDER")
        self.assertEqual(preview["upstream"], "待核对")
        self.initialize()
        self.assertEqual(json.loads(target.read_text()), self.plan)
        stamp = target.stat().st_mtime_ns
        self.initialize()
        self.assertEqual(stamp, target.stat().st_mtime_ns)
        self.assertEqual(list(self.root.rglob("*.md")), [])

    def test_each_repo_has_its_own_tip_and_only_main_stores_context(self):
        peer = self.root.parent / "pay"
        tip = repository(peer)
        self.plan["sources"].append(dict(repo="../pay", scope="src", branch="main"))
        result = self.initialize()
        self.assertEqual([s["commit"] for s in result["sources"]], [self.head, tip])
        self.assertFalse((peer / ".application-knowledge").exists())
        self.assertEqual(self.cli("inspect", "--app", "APP-ORDER")["sources"], result["sources"])

    def test_reject_ambiguous_hosts_and_overlapping_scopes(self):
        self.initialize()
        self.plan["app"] = "APP-OTHER"
        args = ("init", "--plan", self.file)
        self.cli(*args, code=2)
        self.plan["services"][0]["id"] = "APP-OTHER/MS-ORDER"
        self.cli(*args, code=2)
        self.plan["sources"][0]["scope"] = "src/order.py"
        self.cli(*args, code=2)
        self.plan["sources"][0]["scope"] = "../orders"
        self.cli(*args, code=2)
        self.plan["services"] = []
        self.cli(*args, code=2)

    def test_conflict_preserves_legacy_reference_and_reports_candidate(self):
        self.initialize()
        docs = self.root / "docs"
        docs.mkdir()
        legacy = docs / "API-001.md"
        legacy.write_text("---\nid: API-001\n---\n- implements_to: APP-ORDER/MS-ORDER\n")
        (docs / "INDEX-GUIDE.md").write_text("API-001")
        (docs / "dependencies.json").write_text('["API-001"]')
        parent = self.root.parent / "system"
        repository(parent)
        review = self.root.parent / "review.json"
        review.write_text(json.dumps(dict(
            enterprise="评审记录 E1", systems=[str(parent)],
            applications=[dict(app="APP-ORDER", boundary="订单单体", deployment="单进程",
                               services=[dict(id="APP-ORDER/MS-ORDER", duty="采购订单"),
                                         dict(id="APP-ORDER/MS-BUYER", duty="买家订单")])])))

        def snapshot():
            return {p: p.read_bytes() for p in self.root.parent.rglob("*")
                    if p.is_file() and ".git" not in p.parts}

        before = snapshot()
        result = self.cli("federate", "--app", "APP-ORDER", "--review", review,
                          "--docs", "docs", code=1)
        self.assertEqual(before, snapshot())
        row = result["mappings"][0]
        self.assertEqual(row["status"], "blocked")
        self.assertEqual(row["candidates"], ["APP-ORDER/MS-BUYER"])
        self.assertIn("APP-ORDER/MS-ORDER/API-001", row["children"])
        self.assertEqual(set(row["references"]), {"API-001.md", "INDEX-GUIDE.md", "dependencies.json"})
        self.assertEqual(result["rollback"]["repositories"][0]["head"], self.head)
        self.assertTrue(result["blind_spots"])
        legacy.write_text("---\nid: API-001\n---\n- implements_to: APP-ORDER/MS-ORDER, APP-ORDER/MS-BUYER\n")
        result = self.cli("federate", "--app", "APP-ORDER", "--review", review,
                          "--docs", "docs", code=1)
        self.assertIn("API-001.md", result["mappings"][0]["unresolved"])
        self.assertFalse(result["mappings"][0]["children"])

    def test_reuse_requires_unique_parent_and_matching_business_context(self):
        self.plan["services"][0]["bc"] = "BC-ORDER"
        self.initialize()
        subprocess.run(["git", "add", "-f", ".application-knowledge"], cwd=self.root, check=True)
        subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.org",
                        "commit", "-qm", "context"], cwd=self.root, check=True)
        parent = self.root.parent / "system"
        repository(parent)
        review = self.root.parent / "review.json"
        evidence = dict(enterprise="E1", systems=[str(parent)], applications=[self.plan])
        review.write_text(json.dumps(evidence))
        args = ("federate", "--app", "APP-ORDER", "--review", review)
        result = self.cli(*args)
        self.assertEqual(result["mappings"][0]["status"], "reuse")
        self.assertFalse(result["blocked"])
        (self.root / "knowledge-links.yaml").write_text(
            "links:\n  - type: parent\n    path: ../other\n")
        result = self.cli(*args, code=1)
        self.assertIn("现有父库登记冲突", result["blockers"])
        (self.root / "knowledge-links.yaml").write_text("links: []\n")
        evidence["systems"].append("second")
        review.write_text(json.dumps(evidence))
        self.assertTrue(self.cli(*args, code=1)["blocked"])
        evidence["systems"].pop()
        evidence["applications"][0]["services"][0]["bc"] = "BC-OTHER"
        review.write_text(json.dumps(evidence))
        self.assertEqual(self.cli(*args, code=1)["mappings"][0]["status"], "blocked")

    def test_changed_target_snapshot_invalidates_authorization(self):
        args = ("init", "--plan", self.file)
        token = self.cli(*args)["token"]
        self.initialize()
        self.cli(*args, "--apply", token, code=2)
        token = self.cli(*args)["token"]
        self.plan["boundary"] = "变更"
        self.cli(*args, "--apply", token, code=2)

    def test_disjoint_apps_are_independent_and_business_bc_is_singular(self):
        self.plan["sources"][0]["scope"] = "src/order.py"
        self.initialize()
        (self.root / "src/pay.py").write_text("pay")
        subprocess.run(["git", "add", "-f", "src/pay.py"], cwd=self.root, check=True)
        subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.org",
                        "commit", "-qm", "pay"], cwd=self.root, check=True)
        self.plan.update(app="APP-PAY", boundary="支付")
        self.plan["sources"][0]["scope"] = "src/pay.py"
        service = dict(id="APP-PAY/MS-PAY", duty="支付", evidence="src/pay.py")
        self.plan["services"] = [service]
        self.initialize()
        self.assertEqual(self.cli("inspect", "--app", "APP-ORDER")["sources"][0]["scope"],
                         "src/order.py")
        service["bc"] = ["BC-A", "BC-B"]
        self.plan["app"] = "APP-BAD"
        service["id"] = "APP-BAD/MS-PAY"
        other = self.root.parent / "third"
        repository(other)
        self.plan["sources"][0]["scope"] = "src"
        self.root = other
        self.cli("init", "--plan", self.file, code=2)

    def commit(self, path, content):
        (self.root / path).write_text(content)
        subprocess.run(["git", "add", "-f", path], cwd=self.root, check=True)
        subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.org",
                        "commit", "-qm", path], cwd=self.root, check=True)

    def freshness(self, **changes):
        row = dict(self.plan["sources"][0], commit=self.head,
                   entity="APP-ORDER/MS-ORDER/AS-CANCEL", symbol="order.cancel",
                   verified_at="2026-12-01T00:00:00Z", evidence="src/order.py",
                   progress="complete", invalidation_scope=["src/order.py"])
        review = self.root / "review.json"
        review.write_text(json.dumps(dict(app="APP-ORDER", records=[row], **changes)))
        return ("freshness", "--app", "APP-ORDER", "--review", review)

    def test_freshness_docs_then_source(self):
        self.initialize()
        args = self.freshness()
        self.commit("src/README.md", "说明")
        report = self.cli(*args)
        self.assertEqual(report["checks"][0]["status"], "已核实")
        self.assertEqual(report["checks"][0]["changed"], [])
        self.commit("src/order.py", "cancel")
        check = self.cli(*args)["checks"][0]
        self.assertEqual(check["changed"], ["src/order.py"])
        self.assertEqual(check["status"], "有变更待核对")
        self.assertEqual(check["record"]["commit"], self.head)

    def test_freshness_branch_is_separate_and_read_only(self):
        self.initialize()
        subprocess.run(["git", "checkout", "-qb", "dev"], cwd=self.root, check=True)
        self.commit("src/order.py", "candidate")
        args = self.freshness(candidate="dev")

        def files():
            return {p: (p.stat().st_mtime_ns, p.read_bytes())
                    for p in self.root.rglob("*") if p.is_file()}

        before = files()
        report = self.cli(*args)
        self.assertEqual(report["checks"][0]["status"], "已核实")
        self.assertEqual(report["candidate"]["checks"][0]["affected"], ["src/order.py"])
        self.assertEqual(report["sources"][0]["commit"], self.head)
        self.assertEqual(self.cli(*args), report)
        self.cli(*args, "--apply", "token", code=2)
        self.assertEqual(before, files())

    def test_freshness_missing_and_unreachable_baselines_rebuild_only_scope(self):
        self.initialize()
        self.commit("src/unrelated.py", "other")
        args = self.freshness()
        review = json.loads(args[-1].read_text())
        row = review["records"][0]
        review["records"].extend([dict(row, commit="a" * 40), dict(row, commit=None)])
        args[-1].write_text(json.dumps(review))
        valid, lost, missing = self.cli(*args)["checks"]
        self.assertEqual(valid["status"], "已核实")
        for check in (lost, missing):
            self.assertEqual(check["status"], "无法核实")
            self.assertEqual(check["rebuild"], ["src/order.py"])
            self.assertIsNone(check["changed"])

    def test_freshness_gray_and_external_reviews_are_independent(self):
        self.initialize()
        evidence = [dict(kind=k, version=v, environment=e, scope=s, evidence="log#1")
                    for k, v, e, s in [
                        ("runtime", "v2", "prod", "gray-1%"),
                        ("deployment", "v1", "prod", "stable"),
                        ("test", "v2", "qa", "buyer"),
                        ("config", "v3", "prod", "limit"),
                        ("upstream", "v4", "system", "AC-1")]]
        report = self.cli(*self.freshness(external=evidence))
        self.assertEqual(report["checks"][0]["changed"], [])
        self.assertEqual(report["external_reviews"],
                         [dict(item, status="待人工核对") for item in evidence])
        evidence[0]["scope"] = ""
        self.cli(*self.freshness(external=evidence), code=2)

    def test_freshness_unreviewed_source_has_no_implied_baseline(self):
        peer = self.root.parent / "pay"
        repository(peer)
        self.plan["sources"].append(dict(repo="../pay", scope="src", branch="main"))
        self.initialize()
        args = self.freshness()
        report = self.cli(*args)
        self.assertEqual(report["unreviewed"][0]["repo"], "../pay")
        self.assertEqual(report["unreviewed"][0]["rebuild"], ["src/order.py"])
        self.assertEqual(report["unreviewed"][0]["status"], "无法核实")
        review = json.loads(args[-1].read_text())
        review["records"][0]["progress"] = "partial"
        args[-1].write_text(json.dumps(review))
        self.assertEqual(self.cli(*args)["checks"][0]["status"], "部分核实")

    def test_freshness_removed_scope_still_reports_deletion(self):
        self.initialize()
        subprocess.run(["git", "mv", "src", "renamed"], cwd=self.root, check=True)
        self.commit("README.md", "moved")
        report = self.cli(*self.freshness())
        self.assertEqual(report["checks"][0]["affected"], ["src/order.py"])
        self.cli("inspect", "--app", "APP-ORDER", code=2)

    def test_impact_split_preserves_operation_and_preview(self):
        self.initialize()
        self.commit("src/order.py", "def cancel(): return refund()")
        self.commit("src/refund.py", "def refund(): pass")
        _, *args = self.freshness()
        review = json.loads(args[-1].read_text())
        review["records"][0]["locations"] = ["src/order.py", "src/refund.py"]
        args[-1].write_text(json.dumps(review))
        before = self.files_snapshot()
        result = self.cli("impact", *args)
        self.assertEqual(result, self.cli("impact", *args))
        self.cli("impact", *args, "--apply", result["token"], code=2)
        self.assertEqual(before, self.files_snapshot())
        item, = result["objects"]
        self.assertEqual(item["entity"], "APP-ORDER/MS-ORDER/AS-CANCEL")
        self.assertEqual(item["action"], "定位调整")
        self.assertEqual(item["impact"], "修改")
        self.assertEqual(item["locations"], ["src/order.py", "src/refund.py"])

    def files_snapshot(self):
        return {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.root.rglob("*")
                if p.is_file() and ".git" not in p.parts}

    def test_impact_deletion_only_proposes_retirement(self):
        self.initialize()
        _, *args = self.freshness()
        subprocess.run(["git", "rm", "-q", "src/order.py"], cwd=self.root, check=True)
        self.commit("README.md", "removed")
        before = self.files_snapshot()
        item, = self.cli("impact", *args)["objects"]
        self.assertEqual(item["action"], "退役候选")
        self.assertEqual(before, self.files_snapshot())

    def test_impact_across_views(self):
        self.initialize()
        _, *args = self.freshness()
        self.commit("src/order.py", "limit = 3000")
        self.commit("src/other.py", "other")
        data = json.loads(args[-1].read_text())
        row, = data["records"]
        def related(name, **fields):
            data["records"].append(dict(row, entity=name, symbol=name,
                                        invalidation_scope=["src/other.py"],
                                        commit=self.git_tip(), **fields))

        related("DE-ORDER", dependencies=["order.cancel"])
        related("UC-CANCEL", relations=["DE-ORDER"])
        related("TBL-ORDER")
        related("CMP-PAY", dependencies=["unknown"])
        related("MW-DB", conflict="配置与审批不一致")
        related("VO-REASON", new=True)
        args[-1].write_text(json.dumps(data))
        result = self.cli("impact", *args, code=1)
        items = {o["entity"].split("/")[-1]: o for o in result["objects"]}
        self.assertEqual({o["view"] for o in items.values()},
                         {"业务", "产品", "应用", "数据", "技术"})
        self.assertEqual(items["AS-CANCEL"]["action"], "修改")
        self.assertEqual(items["DE-ORDER"]["impact"], "仅验证")
        self.assertEqual(items["UC-CANCEL"]["impact"], "仅验证")
        self.assertEqual(items["TBL-ORDER"]["impact"], "无影响")
        self.assertEqual(items["CMP-PAY"]["action"], "缺证")
        self.assertEqual(items["MW-DB"]["action"], "冲突")
        self.assertEqual(items["VO-REASON"]["action"], "新增")

    def git_tip(self):
        return subprocess.check_output(["git", "rev-parse", "HEAD"],
                                       cwd=self.root, text=True).strip()

    def test_impact_modes_and_external_review_without_diff(self):
        self.initialize()
        entity = "APP-ORDER/MS-ORDER/AS-CANCEL"
        _, *args = self.freshness(external=[dict(kind="config", version="2", environment="gray",
                                                 scope=entity, evidence="config.yml")])
        data = json.loads(args[-1].read_text())
        data["records"].append(dict(data["records"][0], entity="TBL-ORDER",
                                    symbol="table"))
        args[-1].write_text(json.dumps(data))
        result = self.cli("impact", *args, "--mode", "targeted", "--target", entity)
        item, = result["objects"]
        self.assertEqual((item["entity"], item["impact"]), (entity, "仅验证"))
        full = self.cli("impact", *args, "--mode", "full")
        self.assertEqual([o["impact"] for o in full["objects"]], ["仅验证", "仅验证"])
        self.assertNotEqual(full["token"], result["token"])
        for mode in ("incremental", "readonly"):
            report = self.cli("impact", *args, "--mode", mode)
            self.assertEqual(report["objects"][1]["impact"], "无影响")
        self.cli("impact", *args, "--mode", "targeted", code=2)

    def test_impact_git_rename_and_unmapped_addition(self):
        self.initialize()
        _, *args = self.freshness()
        subprocess.run(["git", "mv", "src/order.py", "src/moved.py"], cwd=self.root, check=True)
        self.commit("src/new.py", "new feature")
        result = self.cli("impact", *args)
        item, = result["objects"]
        self.assertEqual(item["action"], "定位调整")
        self.assertEqual(item["locations"], ["src/moved.py"])
        candidate, = result["unmapped"]
        self.assertEqual((candidate["path"], candidate["action"]), ("src/new.py", "新增候选"))

    def test_impact_conflicting_locations_and_missing_base(self):
        self.initialize()
        self.commit("src/second.py", "other")
        _, *args = self.freshness()
        data = json.loads(args[-1].read_text())
        row, = data["records"]
        row["locations"] = ["src/order.py"]
        data["records"].extend([dict(row, locations=["src/second.py"]),
                                dict(row, entity="VO-ID", symbol="id", commit=None)])
        args[-1].write_text(json.dumps(data))
        report = self.cli("impact", *args, code=1)
        self.assertEqual([o["action"] for o in report["objects"]], ["冲突", "缺证"])
        self.assertEqual(report["objects"][1]["impact"], "待核实")

    def batch(self):
        self.initialize()
        self.commit("src/order.py", "changed")
        _, *args = self.freshness()
        data = json.loads(args[-1].read_bytes())
        row = data["records"][0]
        data["records"].append(dict(row, entity="APP-ORDER/MS-ORDER/AS-PAY", symbol="pay"))
        args[-1].write_text(json.dumps(data))
        plan = self.root / "batch.json"
        plan.write_text(json.dumps([dict(entity=row["entity"], content="# 取消订单",
                                         scan_scope=dict(HARD=["APP-ORDER"], SEMANTIC=["订单"],
                                                         POSSIBLE=["订单"]),
                                         evidence="src/order.py#cancel",
                                         verified_at="2026-12-26T10:00:00Z")]))
        return ("archive", *args, "--plan", plan)

    def test_unchanged_content(self):
        args = self.batch()
        self.cli(*args, "--apply", self.cli(*args)["token"])
        plan = args[-1]
        entries = json.loads(plan.read_bytes())
        entries[0]["content"] = "# 未授权范围"
        plan.write_text(json.dumps(entries))
        before = self.files_snapshot()
        self.cli(*args, "--apply", self.cli(*args)["token"], code=2)
        self.assertEqual(before, self.files_snapshot())

    def test_targeted_provider(self):
        args = self.batch()
        data = json.loads(args[4].read_bytes())
        consumer, provider = data["records"]
        self.commit("src/cancel.py", "cancel")
        consumer.update(commit=self.git_tip(), invalidation_scope=["src/cancel.py"],
                        dependencies=["pay"])
        args[4].write_text(json.dumps(data))
        impact = ("impact", *args[1:5])
        for flags in [(), ("--mode", "targeted", "--target", consumer["entity"])]:
            items = self.cli(*impact, *flags)["objects"]
            item = next(o for o in items if o["entity"] == consumer["entity"])
            self.assertEqual(item["via"], [provider["entity"]])

    def test_partial_deletion(self):
        args = self.batch()
        data = json.loads(args[4].read_bytes())
        row, other = data["records"]
        self.commit("src/remaining.py", "remaining")
        other.update(entity=row["entity"], commit=self.git_tip(),
                     invalidation_scope=["src/remaining.py"])
        args[4].write_text(json.dumps(data))
        subprocess.run(["git", "rm", "-q", "src/order.py"], cwd=self.root, check=True)
        self.commit("README.md", "removed")
        item, = self.cli("impact", *args[1:5])["objects"]
        self.assertEqual(item["action"], "缺证")
        self.cli(*args, code=2)

    def test_global_identity(self):
        args = self.batch()
        inputs = {p: p.read_text() for p in (args[4], args[-1])}
        for entity in ("TBL-ORDER", "MW-CACHE"):
            self.set_entity(inputs, entity)
            self.cli("freshness", *args[1:5])
            self.cli(*args, "--apply", self.cli(*args)["token"])
            guide, = self.root.rglob("INDEX-GUIDE.md")
            self.assertIn(entity, guide.read_text())

    def set_entity(self, inputs, entity):
        for path, original in inputs.items():
            path.write_text(original.replace("APP-ORDER/MS-ORDER/AS-CANCEL", entity))

    def test_invalid_identity(self):
        args = self.batch()
        inputs = {p: p.read_text() for p in (args[4], args[-1])}
        for entity in ("APP-ORDER/TBL-ORDER", "APP-ORDER/MS-ORDER/MW-CACHE",
                       "APP-ORDER/MS-UNKNOWN/AS-CANCEL", "APP-ORDER/MS-UNKNOWN/API-CANCEL",
                       "AS-CANCEL", "APP-OTHER/MS-ORDER/API-CANCEL"):
            self.set_entity(inputs, entity)
            before = self.files_snapshot()
            for command in [("freshness", *args[1:5]), args]:
                with self.subTest(entity=entity, command=command[0]):
                    self.cli(*command, code=2)
                    self.assertEqual(before, self.files_snapshot())

    def test_explicit_locations(self):
        args = self.batch()
        self.commit("src/refund.py", "refund")
        data = json.loads(args[4].read_bytes())
        data["records"][0]["locations"] = ["src/refund.py", "src/order.py"]
        args[4].write_text(json.dumps(data))
        preview = self.cli(*args)
        expected = ["src/order.py", "src/refund.py"]
        self.assertEqual(preview["objects"][0]["locations"], expected)
        self.cli(*args, "--apply", preview["token"])
        first = self.cli("freshness", *args[1:5])["checks"][0]
        self.assertEqual(first["record"]["invalidation_scope"], expected)

    def test_batch_archive(self):
        args = self.batch()
        before = self.files_snapshot()
        token = self.cli(*args)["token"]
        self.assertEqual(before, self.files_snapshot())
        self.cli(*args, "--apply", token)
        checks = self.cli("freshness", *args[1:5])["checks"]
        self.assertEqual([c["record"]["commit"] for c in checks], [self.git_tip(), self.head])
        chapter, = self.root.rglob("AS-CANCEL.md")
        self.assertEqual(chapter.read_text(), "# 取消订单")
        guide, = self.root.rglob("INDEX-GUIDE.md")
        self.assertIn("APP-ORDER/MS-ORDER/AS-CANCEL", guide.read_text())

    def test_batch_repeat_and_resume(self):
        args = self.batch()

        def apply():
            return self.cli(*args, "--apply", self.cli(*args)["token"])

        apply()
        before = self.files_snapshot()
        self.assertFalse(apply()["writes"])
        self.assertEqual(before, self.files_snapshot())
        args[-1].write_text(args[-1].read_text().replace("AS-CANCEL", "AS-PAY"))
        apply()
        guide, = self.root.rglob("INDEX-GUIDE.md")
        for name in ("AS-PAY", "AS-CANCEL"):
            self.assertEqual(guide.read_text().count(f"[APP-ORDER/MS-ORDER/{name}]"), 1)
        checks = self.cli("freshness", *args[1:5])["checks"]
        self.assertEqual([c["status"] for c in checks], ["已核实"] * 2)

    def test_batch_conflict_and_stale_snapshots(self):
        args = self.batch()
        plan = args[-1]
        entries = json.loads(plan.read_bytes())
        token = self.cli(*args)["token"]
        for path in (plan, args[4], self.root / ".application-knowledge/APP-ORDER.json"):
            path.touch()
            before = self.files_snapshot()
            self.cli(*args, "--apply", token, code=2)
            self.assertEqual(before, self.files_snapshot())
            token = self.cli(*args)["token"]
        self.commit("src/order.py", "concurrent")
        before = self.files_snapshot()
        self.cli(*args, "--apply", token, code=2)
        self.assertEqual(before, self.files_snapshot())
        self.cli(*args, "--apply", self.cli(*args)["token"])
        token = self.cli(*args)["token"]
        chapter, = self.root.rglob("AS-CANCEL.md")
        chapter.write_text("人工修改")
        before = self.files_snapshot()
        self.cli(*args, "--apply", token, code=2)
        self.assertEqual(before, self.files_snapshot())
        entries[0]["conflicts"] = [dict(level="SEMANTIC", reason="金额冲突")]
        plan.write_text(json.dumps(entries))
        before = self.files_snapshot()
        self.cli(*args, code=1)
        self.assertEqual(before, self.files_snapshot())

    def test_batch_rename_preserves_history(self):
        args = self.batch()
        subprocess.run(["git", "mv", "src/order.py", "src/new.py"], cwd=self.root, check=True)
        self.commit("src/new.py", self.root.name)
        preview = self.cli(*args)
        self.assertEqual(preview["objects"][0]["locations"], ["src/new.py"])
        self.cli(*args, "--apply", preview["token"])
        first, second = self.cli("freshness", *args[1:5])["checks"]
        self.assertEqual(first["record"]["invalidation_scope"], ["src/new.py"])
        self.assertEqual(first["record"]["history"][0]["commit"], self.head)
        self.assertEqual(second["record"]["invalidation_scope"], ["src/order.py"])

    def test_batch_separate_review_preserves_index(self):
        args = self.batch()
        self.cli(*args, "--apply", self.cli(*args)["token"])
        data = json.loads(args[4].read_bytes())
        other = self.root / "other.json"
        other.write_text(json.dumps(dict(app=data["app"], records=data["records"][1:])))
        args[-1].write_text(args[-1].read_text().replace("AS-CANCEL", "AS-PAY"))
        args = (*args[:4], other, *args[5:])
        self.cli(*args, "--apply", self.cli(*args)["token"])
        guide, = self.root.rglob("INDEX-GUIDE.md")
        self.assertIn("AS-CANCEL", guide.read_text())
        self.assertIn("AS-PAY", guide.read_text())

    def test_coverage_questions_follow_main_evidence(self):
        self.initialize()
        answer = dict(entity="APP-ORDER/MS-ORDER/AS-CANCEL", evidence="src/order.py",
                      scope="取消", version=self.head, status="已覆盖")
        _, *args = self.freshness(questions={
            "B01": answer, "A03": dict(answer, status="部分覆盖", gap="缺重试路径"),
            "P01": dict(answer, status="有据不适用", reason="内部清理"),
            "D01": dict(answer, status="待建设", gap="缺清单")})
        before = self.files_snapshot()
        questions = self.cli("coverage", *args)["questions"]
        self.assertEqual(before, self.files_snapshot())
        self.assertEqual(set(questions), set(
            "B01 B02 B03 B04 B05 P01 P02 P03 P04 P05 A01 A02 A03 A04 A05 A06 A07 "
            "D01 D02 D03 D04 D05 T01 T02 T03 T04 T05 T06".split()))
        self.assertEqual([questions[k]["status"] for k in ("B01", "A03", "P01", "D01", "T06")],
                         ["已覆盖", "部分覆盖", "有据不适用", "待建设", "待核实"])
        self.assertEqual(questions["B01"]["locations"], ["src/order.py"])
        self.commit("src/order.py", "changed")
        self.assertEqual(self.cli("coverage", *args)["questions"]["B01"]["status"], "待核实")

    def test_coverage_discloses_inventory_and_limits(self):
        self.initialize()
        entity = "APP-ORDER/MS-ORDER/AS-CANCEL"
        _, *args = self.freshness(dimensions={
            "核心操作": dict(source="目录#订单", total=2, blind=["退款"],
                         verified=[dict(id="取消", entity=entity, version=self.head)])},
            questions={"P02": dict(entity=entity, scope="订单", version=self.head,
                                   status="有据不适用", evidence="src/order.py")})
        report = self.cli("coverage", *args)
        dims = report["dimensions"]
        self.assertEqual(set(dims), set("入口 核心操作 条款 读写 技术依赖 源码 上层映射 时效".split()))
        self.assertEqual(dims["核心操作"], dict(source="目录#订单", total=2, blind=["退款"],
                                               verified=1, percent=50))
        for key in set(dims) - {"核心操作"}:
            self.assertIsNone(dims[key]["total"])
            self.assertTrue(dims[key]["source"] and dims[key]["blind"])
            self.assertNotIn("percent", dims[key])
        self.assertEqual(report["questions"]["P02"]["status"], "待核实")
        self.assertEqual(report["results"], {"本地结构": "通过", "跨库关系": "待核实",
                                             "语义完整性": "待核实", "事实核实": "已核实"})
        self.cli("coverage", *args, "--apply", "x", code=2)
        self.commit("src/order.py", "changed")
        changed = self.cli("coverage", *args)
        self.assertEqual(changed["dimensions"]["核心操作"]["verified"], 0)
        self.assertEqual(changed["results"]["事实核实"], "待核实")

    def test_coverage_rejects_invalid_inventories_and_questions(self):
        self.initialize()
        for row in (dict(total=1), dict(total=-1, source="目录"), dict(total=True, source="目录")):
            _, *args = self.freshness(dimensions={"入口": row})
            self.cli("coverage", *args, code=2)
        _, *args = self.freshness(questions={"B01": dict(status="已覆盖", gap="缺退款路径",
                                                       entity="APP-ORDER/MS-ORDER/AS-CANCEL",
                                                       version=self.head, scope="订单",
                                                       evidence="src/order.py")})
        self.assertEqual(self.cli("coverage", *args)["questions"]["B01"]["status"], "部分覆盖")
