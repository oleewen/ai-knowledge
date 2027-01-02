"""Run sdd.py dispatch --preflight before claiming, --accept APPROVAL.json before integration.

At claim time the coordinator independently stores {"base": "<full SHA>",
"declaration": <approved candidate resources>} outside worker write access.
Only the coordinator selects that claim's file. stdin repeats these fields
and adds candidate. Never derive the approval from the returned payload.

Keep the approved declaration unchanged. Supply active declarations from all
running tickets. Use absolute paths for shared directories and stable service
IDs for databases. Unknown scope is null. No mode grants or releases ownership.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/sdd.py"


class Resources(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.a = self.root / "a"
        self.b = self.root / "b"
        self.a.mkdir()
        self.git("init", "-q")
        (self.a / "schema").mkdir()
        (self.a / "schema/model").write_text("base")
        self.base = self.commit()
        self.git("worktree", "add", "--detach", str(self.b))

    def git(self, *args):
        return subprocess.check_output(["git", "-C", self.a, *args], text=True).strip()

    def commit(self):
        self.git("add", "-A")
        self.git("-c", "user.name=test", "-c", "user.email=test@example.org",
                 "commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def approve(self, scope):
        self.approval = self.root / "approval.json"
        self.original = json.dumps(dict(base=self.base, declaration=scope))
        self.approval.write_text(self.original)

    def check(self, mode, code=0, *, trusted=True, **payload):
        args = [self.approval] if mode == "--accept" and trusted else []
        proc = subprocess.run([sys.executable, "-B", SCRIPT, "dispatch", mode, *args],
                              input=json.dumps(payload), capture_output=True, text=True)
        self.assertEqual(proc.returncode, code, proc.stderr or proc.stdout)
        result = json.loads(proc.stdout)
        self.assertEqual(result.pop("ok"), code == 0)
        result.pop("errors", None)
        return result

    def test_cross_tree(self):
        (self.b / "alias").symlink_to("schema")
        first = dict(workspace=str(self.a), writes=["schema/model"],
                     shared=[str(self.root / "cache")], databases=["test"], ports=[8080])
        for overlap in (dict(writes=["schema/model"]), dict(writes=["alias"]),
                        dict(shared=[str(self.root / "cache/sub")]),
                        dict(databases=["test"]), dict(ports=[8080])):
            peer = dict(workspace=str(self.b), writes=["schema2"])
            data = dict(ready=["1", "2"], active=[], candidates={"1": first, "2": peer})
            self.assertEqual(self.check("--preflight", **data)["batch"], ["1", "2"])
            peer.update(overlap)
            self.assertEqual(self.check("--preflight", **data)["batch"], ["1"])
            self.assertEqual(self.check("--preflight", ready=["2"], active=[first],
                                        candidates={"2": peer})["batch"], [])
        for unknown in (None, dict(workspace=str(self.b))):
            data["candidates"]["2"] = unknown
            self.assertEqual(self.check("--preflight", 1, **data)["batch"], [])
            self.assertEqual(self.check("--preflight", serial_safe=True, **data)["batch"], ["1"])

    def test_accept_checks_both_sides_of_rename_and_keeps_evidence(self):
        scope = dict(workspace=str(self.a), writes=["schema"])
        self.approve(scope)
        (self.a / "schema/model").write_text("changed")
        data = dict(declaration=scope, base=self.base, candidate=self.commit())
        self.assertEqual(self.check("--accept", **data)["changed"], ["schema/model"])
        (self.a / "schema/model").rename(self.a / "schema2")
        data["candidate"] = self.commit()
        result = self.check("--accept", 1, **data)
        self.assertEqual(result["changed"], ["schema/model", "schema2"])
        self.assertEqual(result["outside"], ["schema2"])
        self.assertEqual(self.git("rev-parse", "HEAD"), data["candidate"])
        self.assertEqual(self.git("status", "--porcelain"), "")
        scope["writes"] = ["schema2"]
        self.approve(scope)
        self.assertEqual(self.check("--accept", 1, **data)["outside"], ["schema/model"])
        data["base"] = "HEAD"
        self.assertIn("error", self.check("--accept", 1, **data))

    def test_untrusted_replacement_cannot_authorize_changes(self):
        scope = dict(workspace=str(self.a), writes=["schema"])
        self.approve(scope)
        (self.a / "outside").write_text("unauthorized")
        candidate = self.commit()
        for declaration, base in ((dict(scope, writes=["schema", "outside"]), self.base),
                                  (scope, candidate)):
            with self.subTest(base=base):
                data = dict(declaration=declaration, base=base, candidate=candidate)
                self.check("--accept", 1, trusted=False, **data)
                result = self.check("--accept", 1, **data)
                self.assertIn("批准", result["error"])
                self.assertEqual(result["base"], self.base)
                self.assertEqual(result["outside"], ["outside"])
                self.assertEqual(self.approval.read_text(), self.original)
                self.assertEqual(self.git("rev-parse", "HEAD"), candidate)

    def test_preflight_aliases_do_not_expand_acceptance(self):
        config = self.root / ".git/config"
        config.parent.mkdir()
        config.write_text("fixture")
        link = self.root / "other-name"
        link.hardlink_to(config)
        (self.b / "other-model").hardlink_to(self.a / "schema/model")
        for left, right in ((".git/config", ".git/CONFIG"),
                            (".git/config", "other-name"),
                            ("Café", "Cafe\u0301"),
                            ("Café", "CAFE\u0301/sub/file")):
            with self.subTest(left=left, right=right):
                first = dict(workspace=str(self.a), writes=["one"], shared=[str(self.root / left)])
                peer = dict(workspace=str(self.b), writes=["two"], shared=[str(self.root / right)])
                result = self.check("--preflight", ready=["2"], active=[first],
                                    candidates={"2": peer})
                self.assertEqual(result["batch"], [])
        for other in ("SCHEMA", "other-model"):
            with self.subTest(other=other):
                tasks = {"1": dict(workspace=str(self.a), writes=["schema/model"]),
                         "2": dict(workspace=str(self.b), writes=[other])}
                result = self.check("--preflight", ready=list(tasks), active=[], candidates=tasks)
                self.assertEqual(result["batch"], ["1"])
        scope = dict(workspace=str(self.a), writes=["SCHEMA"])
        self.approve(scope)
        (self.a / "schema/model").write_text("changed")
        result = self.check("--accept", 1, declaration=scope, base=self.base, candidate=self.commit())
        self.assertEqual(result["outside"], ["schema/model"])

    def test_explicit_directories_only(self):
        cache = self.root / "cache"
        (cache / "nested").mkdir(parents=True)
        model = self.a / "schema/model"
        (cache / "nested/item").hardlink_to(model)
        (self.b / "out").hardlink_to(model)
        first = dict(workspace=str(self.a), writes=["schema/"])
        peer = dict(workspace=str(self.b), writes=["out"])
        data = dict(ready=["1", "2"], active=[], candidates={"1": first, "2": peer})
        self.assertEqual(self.check("--preflight", **data)["batch"], ["1"])
        first.update(writes=["other"], shared=[str(cache)])
        self.assertEqual(self.check("--preflight", **data)["batch"], ["1"])
        peer.update(writes=["independent"])
        (self.a / "unrelated").symlink_to(cache)
        self.assertEqual(self.check("--preflight", **data)["batch"], ["1", "2"])
        (cache / "alias").symlink_to(self.b)
        self.assertEqual(self.check("--preflight", **data)["batch"], ["1"])
        first.update(shared=[], writes=["unrelated"])
        self.assertEqual(self.check("--preflight", **data)["batch"], ["1"])
        first.update(writes=["schema"])
        for n in range(1025):
            (self.a / "schema" / str(n)).touch()
        self.assertEqual(self.check("--preflight", **data)["batch"], ["1"])

    def test_pilot_dispatch_contract(self):
        refs = SCRIPT.parents[1] / "references"
        for page in ("commands.md", "contracts/execution.md"):
            legacy = (refs / page).read_text().split("### 同仓试点", 1)[1]
            self.assertIn("scheduling.md#同仓试点（默认关闭）", legacy)
        preset = (refs / "contracts/scheduling.md").read_text()
        section = preset.split("### 同仓试点（默认关闭）", 1)[1].split("\n## ", 1)[0]
        for term in ("独立集成工作树", "派工前", "active", "独立保管",
                     "转 implemented 前", "停止接收", "不得降级"):
            self.assertIn(term, section)
        self.assertLess(section.index("--preflight"), section.index("--accept APPROVAL.json"))
        (self.a / "schema/model").write_text("changed")
        candidate = self.commit()
        section = (section.replace("/work/a", str(self.a)).replace("/work/b", str(self.b))
                   .replace("<BASE>", self.base).replace("<CANDIDATE>", candidate))
        batch, approval, returned = [
            json.loads(block.split("~~~", 1)[0]) for block in section.split("~~~json\n")[1:]
        ]
        self.assertTrue(batch["active"])
        self.assertEqual(self.check("--preflight", **batch)["batch"], ["01"])
        self.assertEqual(approval["declaration"], batch["candidates"]["01"])
        self.approval = self.root / "APPROVAL.json"
        self.approval.write_text(json.dumps(approval))
        self.assertEqual(self.check("--accept", **returned)["changed"], ["schema/model"])

    def test_physical_refill_and_start_resources(self):
        first = dict(workspace=str(self.a), writes=["schema/model"], ports=[8080])
        peer = dict(workspace=str(self.b), writes=["schema/model"])
        data = dict(resource_version=2, ready=["1", "2"], active=[],
                    candidates={"1": first, "2": peer})
        result = self.check("--preflight", **data)
        self.assertEqual(result["batch"], ["1", "2"])
        for tree, behavior in ((self.a, "refund"), (self.b, "ledger")):
            (tree / "schema/model").write_text(behavior)
        self.assertEqual((self.a / "schema/model").read_text(), "refund")
        self.assertEqual((self.b / "schema/model").read_text(), "ledger")
        keys = result["resources"]
        peer["exclusive"] = True
        self.assertEqual(self.check("--preflight", **data)["batch"], ["1"])
        window = dict(data, ready=["2", "1"], serial_safe=True)
        self.assertEqual(self.check("--preflight", **window)["batch"], ["2"])
        self.assertEqual(self.check("--preflight", **dict(window, active=[peer]))["batch"], [])
        peer.pop("exclusive")
        self.assertEqual(self.check("--preflight", **dict(data, active=[None]), code=1)["batch"], [])
        for field, value in (("ports", [8080]), ("databases", ["refund"]),
                             ("shared", [str(self.root / "cache")])):
            first[field] = peer[field] = value
            self.assertEqual(self.check("--preflight", **data)["batch"], ["1"])
            peer.pop(field)
        from scripts.lib.dispatch import propose
        request = dict(ready=["2"], active=keys["1"], candidates={"2": keys["2"]})
        self.assertEqual(propose(request, limit=1)["batch"], ["2"])
        peer["ports"] = [8080]
        blocked = self.check("--preflight", **dict(data, active=[first],
                                                  ready=["2"]))
        self.assertEqual(blocked["batch"], [])
        self.assertEqual(blocked["resources"], {})

    def test_physical_accept_binds_business_review_to_clean_candidate(self):
        scope = dict(workspace=str(self.a))
        (self.a / "refund").write_text("new route")
        candidate = self.commit()
        data = dict(base=self.base, declaration=scope, candidate=candidate)
        review = dict(candidate=candidate, in_scope=True, compatible=True)
        self.approval = self.root / "review.json"

        def inspect(code, **changes):
            record = dict(resource_version=2, base=self.base, declaration=scope,
                          review=dict(review, **changes))
            self.approval.write_text(json.dumps(record))
            return self.check("--accept", code, **data)

        self.assertEqual(inspect(0)["changed"], ["refund"])
        inspect(1, in_scope=False)
        inspect(1, compatible=None)
        inspect(1, candidate=self.base)
        external = self.a / "user-note"
        external.write_text("keep")
        inspect(1)
        self.assertEqual(external.read_text(), "keep")
        self.commit()
        inspect(1)
