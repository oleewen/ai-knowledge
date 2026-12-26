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
