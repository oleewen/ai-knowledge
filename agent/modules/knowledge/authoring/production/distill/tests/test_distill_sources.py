"""children-based source discovery, snapshot ownership and partial distillation."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

_AGENT = Path(__file__).resolve().parents[6]
if str(_AGENT) not in sys.path:
    sys.path.insert(0, str(_AGENT))

from modules.knowledge.authoring.production import distill as d  # noqa: E402

SCRIPT = _AGENT / "skills" / "kn-distill" / "scripts" / "distill.py"
PARENT_ID = "KB-00000000-0000-4000-8000-000000000001"
PARENT_URL = "https://example.invalid/trade/sys.git"


class SourceScopeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.home = self.root / "home"
        (self.home / ".agents").mkdir(parents=True)
        self.workspace = self.root / "work"
        self.workspace.mkdir()
        (self.home / ".agents" / "configs").write_text(
            f"WORK_SPACE={self.workspace}\n", encoding="utf-8")
        self.gitconfig = self.root / "gitconfig"
        self.mappings = []
        self.gitconfig.write_text("", encoding="utf-8")
        env = patch.dict(os.environ, dict(
            HOME=str(self.home), GIT_CONFIG_NOSYSTEM="1", GIT_ALLOW_PROTOCOL="file",
            GIT_CONFIG_GLOBAL=str(self.gitconfig)))
        env.start()
        self.addCleanup(env.stop)
        self.parent = self.root / "parent"
        self.parent.mkdir()
        self.git(self.parent, "init", "-q", "-b", "main")
        self.git(self.parent, "remote", "add", "origin", PARENT_URL)
        self.counter = 100

    def git(self, repo, *args):
        return subprocess.check_output(
            ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", *args],
            cwd=repo, stderr=subprocess.PIPE, text=True).strip()

    def child(self, name, *, layer="application", parent_ref=None, remote_state="ok",
              library_id=None, feature_name=None):
        self.counter += 1
        cid = library_id or f"KB-00000000-0000-4000-8000-{self.counter:012d}"
        url = f"https://example.invalid/trade/{name}.git"
        source = self.root / "sources" / name
        docs = source / "docs"
        docs.mkdir(parents=True)
        self.git(source, "init", "-q", "-b", "main")
        metadata = dict(schemaVersion="1.0.0", id=cid, name=name, layer=layer)
        if parent_ref is not None:
            metadata["parent"] = parent_ref
        (docs / "knowledge.yaml").write_text(
            yaml.safe_dump(metadata, allow_unicode=True, sort_keys=False), encoding="utf-8")
        (docs / "README.md").write_text("remote base\n", encoding="utf-8")
        self.git(source, "add", ".")
        self.git(source, "commit", "-q", "-m", "base")
        main = self.git(source, "rev-parse", "HEAD")
        feature = None
        if feature_name:
            self.git(source, "checkout", "-q", "-b", "feature")
            (docs / "knowledge.yaml").write_text(
                yaml.safe_dump(dict(metadata, name=feature_name), allow_unicode=True,
                               sort_keys=False), encoding="utf-8")
            (docs / "README.md").write_text("feature content\n", encoding="utf-8")
            self.git(source, "commit", "-q", "-am", "feature")
            feature = self.git(source, "rev-parse", "HEAD")
            self.git(source, "checkout", "-q", "main")
        if remote_state == "ok":
            bare = self.root / "remotes" / f"{name}.git"
            bare.parent.mkdir(exist_ok=True)
            subprocess.run(["git", "clone", "--quiet", "--bare", "--", str(source), str(bare)],
                           check=True)
            self.mappings.append((url, bare.as_uri()))
        elif remote_state == "missing":
            self.mappings.append((url, (self.root / "missing" / f"{name}.git").as_uri()))
        self.gitconfig.write_text("".join(
            f'[url "{target}"]\n\tinsteadOf = {origin}\n' for origin, target in self.mappings),
            encoding="utf-8")
        return dict(id=cid, repository=url, directory="docs"), main, feature

    def write_parent(self, refs, *, layer="system"):
        metadata = dict(schemaVersion="1.0.0", id=PARENT_ID, name="交易系统知识库",
                        layer=layer, children=refs)
        (self.parent / "knowledge.yaml").write_text(
            yaml.safe_dump(metadata, allow_unicode=True, sort_keys=False), encoding="utf-8")

    def cli(self, action, *args, code=0):
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), action, "--doc", str(self.parent), *args],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stderr)
        if code == 0:
            return json.loads(result.stdout)
        return result

    def test_full_scope_blocks_when_registered_sources_unavailable(self):
        order, order_commit, _ = self.child("订单应用")
        payment, payment_commit, _ = self.child("支付应用")
        fulfill, _, _ = self.child("履约应用", remote_state="missing")
        refund, _, _ = self.child("退款应用", remote_state="missing")
        self.write_parent([order, payment, fulfill, refund])
        (self.parent / "knowledge-links.yaml").write_text(
            "links:\n  - type: child\n    name: stale-slot\n    path: stale\n", encoding="utf-8")
        (self.parent / "stale").mkdir()
        (self.parent / "stale" / "knowledge.yaml").write_text(
            yaml.safe_dump(dict(schemaVersion="1.0.0",
                                id="KB-00000000-0000-4000-8000-000000000099",
                                name="stale-slot", layer="application")), encoding="utf-8")
        scope = d.attribution_scope(self.parent, formal=True)
        self.assertEqual(scope["structure"], "knowledge-v1")
        self.assertFalse(scope["readable"])
        self.assertFalse(scope["complete"])
        self.assertEqual(scope["owners"], [])
        self.assertEqual(scope["coverage"]["mode"], "full")
        self.assertEqual(len(scope["sources"]), 4)
        self.assertTrue(all(item["name"] != "stale-slot" for item in scope["sources"]))
        by_id = {item["id"]: item for item in scope["sources"]}
        self.assertEqual(by_id[order["id"]]["status"], "verified")
        self.assertEqual(by_id[order["id"]]["commit"], order_commit)
        self.assertEqual(by_id[payment["id"]]["commit"], payment_commit)
        self.assertEqual(by_id[fulfill["id"]]["status"], "unavailable")
        self.assertIn(fulfill["id"], str(scope["gaps"]))

        overview = self.parent / "overview.md"
        overview.write_text(
            "| 要点 | 说明 | 待归档 |\n| --- | --- | --- |\n"
            "| order | old order |  |\n| manual | keep |  |\n", encoding="utf-8")
        before = overview.read_bytes()
        args = ["--overview", str(overview),
                "--candidate", "order|new order|application|订单应用",
                "--candidate", "fulfill|new fulfill|application|履约应用"]
        preview = self.cli("preview", *args)
        self.assertFalse(preview["writable"])
        self.assertEqual(preview["replace_keys"], [])
        self.assertIn(fulfill["id"], str(preview["gaps"]))
        self.cli("apply", *args, "--approve", preview["approval"], code=1)
        self.assertEqual(overview.read_bytes(), before)

    def test_partial_scope_updates_only_sufficient_sources_and_preserves_missing(self):
        order, order_commit, _ = self.child("订单应用")
        payment, payment_commit, _ = self.child("支付应用")
        fulfill, _, _ = self.child("履约应用", remote_state="missing")
        refund, _, _ = self.child("退款应用", remote_state="missing")
        self.write_parent([order, payment, fulfill, refund])
        overview = self.parent / "overview.md"
        overview.write_text(
            "| 要点 | 说明 | 待归档 |\n| --- | --- | --- |\n"
            "| order | old order |  |\n| payment | old payment |  |\n"
            "| fulfill | keep fulfillment |  |\n| manual | keep manual |  |\n",
            encoding="utf-8")
        args = ["--overview", str(overview),
                "--scope", f"{order['id']},{payment['id']}",
                "--candidate", "order|new order|application|订单应用",
                "--candidate", "payment|new payment|application|支付应用",
                "--candidate", "fulfill|new fulfillment|application|履约应用"]
        preview = self.cli("preview", *args)
        self.assertTrue(preview["writable"])
        self.assertTrue(preview["partial"])
        self.assertEqual(preview["replace_keys"], ["order", "payment"])
        self.assertEqual(preview["coverage"]["selected"], [order["id"], payment["id"]])
        self.assertEqual(preview["coverage"]["verified"], [order["id"], payment["id"]])
        self.assertEqual(preview["coverage"]["uncovered"], [fulfill["id"], refund["id"]])
        self.assertIn(fulfill["id"], str(preview["gaps"]))
        commits = {item["id"]: item["commit"] for item in preview["sources"]}
        self.assertEqual(commits[order["id"]], order_commit)
        self.assertEqual(commits[payment["id"]], payment_commit)
        applied = self.cli("apply", *args, "--approve", preview["approval"])
        self.assertTrue(applied["writes"])
        text = overview.read_text(encoding="utf-8")
        self.assertIn("new order", text)
        self.assertIn("new payment", text)
        self.assertIn("keep fulfillment", text)
        self.assertNotIn("new fulfillment", text)
        self.assertIn("keep manual", text)

    def test_partial_scope_including_unavailable_reports_gap_but_updates_verified(self):
        order, _, _ = self.child("订单应用")
        missing, _, _ = self.child("支付应用", remote_state="missing")
        self.write_parent([order, missing])
        overview = self.parent / "overview.md"
        overview.write_text(
            "| 要点 | 说明 | 待归档 |\n| --- | --- | --- |\n"
            "| order | old order |  |\n| payment | keep payment |  |\n",
            encoding="utf-8")
        args = ["--overview", str(overview),
                "--scope", f"{order['id']},{missing['id']}",
                "--candidate", "order|new order|application|订单应用",
                "--candidate", "payment|new payment|application|支付应用"]
        preview = self.cli("preview", *args)
        self.assertTrue(preview["writable"])
        self.assertTrue(preview["partial"])
        self.assertEqual(preview["replace_keys"], ["order"])
        self.assertIn(missing["id"], str(preview["gaps"]))
        self.cli("apply", *args, "--approve", preview["approval"])
        text = overview.read_text(encoding="utf-8")
        self.assertIn("new order", text)
        self.assertIn("keep payment", text)
        self.assertNotIn("new payment", text)

    def test_explicit_source_records_requested_branch_and_actual_commit(self):
        order, main_commit, feature_commit = self.child(
            "订单应用", feature_name="订单应用-分支")
        self.write_parent([order])
        default = d.attribution_scope(self.parent, formal=True)
        default_source = default["sources"][0]
        self.assertEqual(default_source["requested"], None)
        self.assertEqual(default_source["commit"], main_commit)
        self.assertEqual(default_source["name"], "订单应用")
        explicit = d.attribution_scope(
            self.parent, formal=True, sources={order["id"]: "feature"})
        item = explicit["sources"][0]
        self.assertEqual(item["status"], "verified")
        self.assertEqual(item["requested"], "feature")
        self.assertEqual(item["commit"], feature_commit)
        self.assertEqual(item["name"], "订单应用-分支")
        self.assertEqual(item["source"], order["repository"])
        overview = self.parent / "overview.md"
        overview.write_text(
            "| 要点 | 说明 | 待归档 |\n| --- | --- | --- |\n", encoding="utf-8")
        preview = self.cli(
            "preview", "--overview", str(overview),
            "--source", f"{order['id']}=feature",
            "--candidate", "order|feature fact|application|订单应用-分支")
        self.assertEqual(preview["replace_keys"], ["order"])
        self.assertEqual(preview["sources"][0]["requested"], "feature")
        self.assertEqual(preview["sources"][0]["commit"], feature_commit)

    def test_local_mode_reads_working_copy_and_records_explicit_local_evidence(self):
        order, main_commit, _ = self.child("订单应用")
        self.write_parent([order])
        local = self.workspace / "order-local"
        bare = self.root / "remotes" / "订单应用.git"
        subprocess.run(["git", "clone", "--quiet", "--", str(bare), str(local)], check=True)
        self.git(local, "remote", "set-url", "origin", order["repository"])
        (local / "docs" / "knowledge.yaml").write_text(
            yaml.safe_dump(dict(schemaVersion="1.0.0", id=order["id"],
                                name="本地订单", layer="application"),
                           allow_unicode=True, sort_keys=False), encoding="utf-8")
        formal = d.attribution_scope(self.parent, formal=True)
        self.assertEqual(formal["sources"][0]["name"], "订单应用")
        self.assertEqual(formal["sources"][0]["commit"], main_commit)
        local_scope = d.attribution_scope(self.parent, formal=False)
        source = local_scope["sources"][0]
        self.assertEqual(source["status"], "verified")
        self.assertEqual(source["name"], "本地订单")
        self.assertEqual(source["mode"], "local-default")
        self.assertEqual(source["source"], "local")
        self.assertEqual(source["commit"], main_commit)
        self.assertTrue(source["worktree"])
        self.assertTrue(source["dirty"])
        explicit = d.attribution_scope(
            self.parent, formal=True, sources={order["id"]: str(local)})
        item = explicit["sources"][0]
        self.assertEqual(item["status"], "verified")
        self.assertEqual(item["name"], "本地订单")
        self.assertEqual(item["mode"], "local-explicit")
        self.assertEqual(item["requested"], str(local))

    def test_layers_identity_and_parent_conflict_are_verified_per_snapshot(self):
        good, _, _ = self.child("未声明父库")
        conflict_parent = dict(id="KB-00000000-0000-4000-8000-0000000000ff",
                               repository=PARENT_URL, directory=".")
        conflict, _, _ = self.child("冲突子库", parent_ref=conflict_parent)
        wrong_layer, _, _ = self.child("错层子库", layer="system")
        wrong_id, _, _ = self.child("错壳子库",
                                    library_id="KB-00000000-0000-4000-8000-0000000000aa")
        ref_wrong_id = dict(wrong_id, id="KB-00000000-0000-4000-8000-0000000000bb")
        self.write_parent([good, conflict, wrong_layer, ref_wrong_id])
        scope = d.attribution_scope(self.parent, formal=True)
        self.assertFalse(scope["complete"])
        by_id = {item["id"]: item for item in scope["sources"]}
        self.assertEqual(by_id[good["id"]]["status"], "verified")
        self.assertIn("父库", str(scope["warnings"]))
        self.assertEqual(by_id[conflict["id"]]["status"], "inconsistent")
        self.assertIn("冲突", by_id[conflict["id"]]["reason"])
        self.assertEqual(by_id[wrong_layer["id"]]["status"], "inconsistent")
        self.assertIn("层级", by_id[wrong_layer["id"]]["reason"])
        self.assertEqual(by_id[ref_wrong_id["id"]]["status"], "inconsistent")
        self.assertIn("ID", by_id[ref_wrong_id["id"]]["reason"])

    def test_parent_without_remote_makes_matching_backlink_conflict(self):
        order, _, _ = self.child(
            "订单应用", layer="application",
            parent_ref=dict(id=PARENT_ID, repository=PARENT_URL, directory="."))
        self.write_parent([order])
        self.git(self.parent, "remote", "remove", "origin")
        scope = d.attribution_scope(self.parent, formal=True)
        self.assertFalse(scope["complete"])
        self.assertEqual(scope["owners"], [])
        source = scope["sources"][0]
        self.assertEqual(source["backlink"], "conflict")
        self.assertEqual(source["status"], "inconsistent")
        self.assertIn("子库父库声明冲突", source["reason"])


if __name__ == "__main__":
    unittest.main()
