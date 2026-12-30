"""Exercise the shipped skill boundary against disposable, committed libraries."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

AGENT = Path(__file__).resolve().parents[2]

SOLUTION = ("## 方案\n- 类型: BS\n- ID: BS-A\n"
            "- 属性 owner: 组织\n- 属性 goal: 交付\n"
            "- 属性 boundary: 订单\n- 属性 enterprise_parent: 集团\n")


class ChapterLibrary(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.root = self.repo / "library"
        self.out = self.repo / "derived"
        self.chapter = self.root / "knowledge/business/chapters/domain.md"
        self.chapter.parent.mkdir(parents=True)
        self.git("init", "-q", "-b", "main")
        self.chapter.write_text("## 订单域\n- 类型: BD\n- ID: LOCAL-A\n处理订单。\n")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", self.repo, *args], text=True).strip()

    def commit(self):
        self.git("add", "library")
        self.git("-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-qm", "snapshot")
        return self.git("rev-parse", "HEAD")

    def cli(self, action, *args, skill="build", commit=None, fail=False):
        script = AGENT / f"skills/kn-{skill}/scripts/{skill}.py"
        version = ["--commit", commit] if commit else ["--branch", "main"]
        result = subprocess.run([sys.executable, "-B", script, "chapters", action,
                                 "--root", self.root, "--output", self.out, *version, *args],
                                text=True, capture_output=True)
        self.assertEqual(result.returncode, int(fail), result.stderr + result.stdout)
        return json.loads(result.stdout)


class Chapters(ChapterLibrary):
    def test_committed_library_build_and_repeat(self):
        rev = self.commit()
        self.chapter.write_text("## 未提交")
        first = self.cli("build")
        self.assertEqual(first["commit"], rev)
        entity = self.out / "enterprise/knowledge/business/BD/LOCAL-A.md"
        self.assertIn("处理订单", entity.read_text())
        self.assertTrue((self.out / "templates.json").is_file())
        index = json.loads((self.out / "index.json").read_bytes())
        self.assertEqual(index["commit"], rev)
        self.assertEqual(index["model"], "definitions-1")
        self.assertEqual(index["validation"], "full")
        self.assertEqual(first["model_sha256"], index["model_sha256"])
        before = entity.stat().st_mtime_ns
        self.assertEqual(self.cli("build", commit=rev)["changed"], [])
        self.assertEqual(before, entity.stat().st_mtime_ns)
        original = self.out
        self.out = self.repo / "fresh"
        self.out.mkdir()
        self.cli("build", commit=rev)
        for path in first["changed"]:
            self.assertEqual((original / path).read_bytes(), (self.out / path).read_bytes())

    def test_upstream_host_shared_graph_and_nested_fields(self):
        upstream = self.root / "other"
        folder = upstream / "knowledge/application/chapters"
        folder.mkdir(parents=True)
        (folder / "app.md").write_text(SOLUTION)
        rev = self.commit()
        self.chapter.write_text("## 订单\n- 类型: BSD\n- ID: BSD-X\n- 宿主: BS-A\n"
                                "- 关系 domain: BD-X\n## 领域\n- 类型: BD\n- ID: BD-X\n")
        self.commit()
        args = ["--upstream", f"{upstream}@{rev}"]
        self.cli("validate", fail=True)
        result = self.cli("build", *args)
        graph = result["entities"]
        self.assertEqual(set(graph), {"BSD-X", "BD-X"})
        self.assertEqual(graph["BD-X"]["incoming"], [["domain", "BSD-X"]])
        self.assertEqual(len(list(self.out.rglob("*.md"))), 2)
        for skill, action in [("index", "index"), ("ontology", "validate")]:
            self.assertEqual(self.cli(action, *args, skill=skill)["entities"], graph)

    def test_business_root_requires_domain_from_pinned_enterprise(self):
        upstream = self.root / "enterprise"
        chapter = upstream / "knowledge/business/chapters/enterprise.md"
        chapter.parent.mkdir(parents=True)
        chapter.write_text(SOLUTION + "## 订单域\n- 类型: BD\n- ID: BD-A\n")
        enterprise = self.commit()
        chapter.write_text(SOLUTION)
        without_domain = self.commit()

        root = "## 订单子域\n- 类型: BSD\n- ID: BSD-A\n- 宿主: BS-A\n"
        self.chapter.write_text(root + "- 关系 domain: BD-A\n")
        business = self.commit()
        args = ["--upstream", f"{upstream}@{enterprise}"]
        result = self.cli("build", *args, commit=business)
        self.assertEqual(set(result["entities"]), {"BSD-A"})
        self.assertIn(["domain", "BD-A"], result["entities"]["BSD-A"]["edges"])
        self.assertEqual([p.name for p in self.out.rglob("*.md")], ["BSD-A.md"])

        broken = self.cli("build", "--upstream", f"{upstream}@{without_domain}", commit=business, fail=True)
        self.assertIn("BD-A", broken["error"])
        self.chapter.write_text(root)
        self.commit()
        self.assertIn("BSD-A 根须指定 BD", self.cli("build", *args, fail=True)["error"])

    def test_nested_stable_local_ids_full_validation(self):
        head = ("## 流程\n- 类型: EC\n- ID: EC-A\n## 阶段\n- 类型: VS\n- ID: VS-X\n"
                "```yaml knowledge\nattributes:\n  stages:\n")
        for order in (["VSS-A", "VSS-B"], ["VSS-B", "VSS-A"], ["VSS-A", "VSS-A"]):
            items = "".join(f"    - {{local_id: {key}, requires: [EC-A]}}\n" for key in order)
            self.chapter.write_text(head + items + "```\n")
            self.commit()
            if order[0] == order[1]:
                self.cli("build", fail=True)
                continue
            graph = self.cli("build")["entities"]
            self.assertEqual(set(graph), {"VS-X", "EC-A"})
            stages = graph["VS-X"]["declaration"]["attributes"]["stages"]
            self.assertEqual([stage["local_id"] for stage in stages], order)
            self.assertIn(["requires", "EC-A"], graph["VS-X"]["edges"])

    def test_config_history_and_read_only_fallback(self):
        config = self.root / "settings.json"
        config.write_text('{"ttl": 600}')
        self.chapter.write_text(self.chapter.read_text() + "```yaml knowledge\nbindings:\n"
                                "  - {path: settings.json, field: ttl, scope: 测试, unit: 秒, max: 300}\n```\n")
        a = self.commit()
        old = self.cli("build")
        config.write_text('{"ttl": 240}')
        b = self.commit()
        config.write_text('{"ttl": 2}')
        latest = self.cli("query", "--id", "LOCAL-A", skill="ontology")
        self.assertEqual(latest["commit"], b)
        self.assertIn("enterprise/knowledge/business/BD/LOCAL-A.md", latest["changed"])
        self.assertEqual(latest["entities"]["LOCAL-A"]["evidence"][0]["value"], 240)
        self.assertEqual(latest["entities"]["LOCAL-A"]["evidence"][0]["status"], "满足")
        self.assertEqual(old["entities"]["LOCAL-A"]["evidence"][0]["status"], "超限")
        self.assertEqual(self.cli("validate", commit=a)["changed"], [])
        self.cli("export", fail=True)
        self.cli("build")
        self.assertEqual(self.cli("export")["changed"], [])
        self.assertEqual(self.cli("build", commit=a)["entities"], old["entities"])
        config.write_text('{"ttl": 600}')
        self.commit()
        self.assertEqual(self.cli("query", "--id", "LOCAL-A")["entities"], old["entities"])

    def test_source_alias_cannot_override_chapter_commit(self):
        config = self.root / "settings.json"
        config.write_text('{"ttl": 600}')
        base = self.commit()
        config.write_text('{"ttl": 240}')
        self.chapter.write_text(self.chapter.read_text() + "```yaml knowledge\nbindings:\n"
                                f"  - {{repo: self, commit: {base}, path: library/settings.json, "
                                "scope: 测试, unit: 秒, field: ttl}\n```\n")
        candidate = self.commit()
        linked = self.repo / "linked"
        self.git("worktree", "add", "-q", "--detach", linked, base)
        clone = self.repo / "clone"
        self.git("clone", "-q", self.repo, clone)

        for source in (self.repo, linked, clone):
            with self.subTest(source=source):
                result = self.cli("validate", "--source", f"self={source}", commit=candidate)
                evidence = result["entities"]["LOCAL-A"]["evidence"][0]
                if source == clone:
                    self.assertEqual(evidence["value"], 600)
                else:
                    self.assertEqual(evidence["status"], "待核实")
                    self.assertNotIn("value", evidence)

    def test_bound_repository_never_uses_head_or_local_fallback(self):
        remote = self.repo / "remote"
        remote.mkdir()
        self.git("-C", remote, "init", "-q")
        config = remote / "settings.json"

        def change(value):
            config.write_text(json.dumps({"ttl": value}))
            self.git("-C", remote, "add", ".")
            self.git("-C", remote, "-c", "user.name=test", "-c", "user.email=test@example.org",
                     "commit", "-qm", "config")
            return self.git("-C", remote, "rev-parse", "HEAD")

        a = change(600)
        change(240)
        (self.root / "settings.json").write_text('{"ttl": 1}')
        self.chapter.write_text(self.chapter.read_text() + "```yaml knowledge\nbindings:\n"
                                f"  - {{repo: config, commit: {a}, path: settings.json, "
                                "scope: 测试, unit: 秒, field: ttl, max: 300}\n```\n")
        self.commit()
        self.assertEqual(self.cli("validate")["entities"]["LOCAL-A"]["evidence"][0]["status"], "待核实")
        args = ["--source", f"config={remote}"]
        self.assertEqual(self.cli("build", *args)["entities"]["LOCAL-A"]["evidence"][0]["value"], 600)
        self.chapter.write_text(self.chapter.read_text().replace(a, "HEAD"))
        self.commit()
        self.assertEqual(self.cli("validate", *args)["entities"]["LOCAL-A"]["evidence"][0]["status"], "待核实")

    def test_guard_external_changes_omissions_and_untracked_collisions(self):
        a = self.commit()
        self.cli("build")
        entity = self.out / "enterprise/knowledge/business/BD/LOCAL-A.md"
        original = entity.read_bytes()
        first_index = (self.out / "index.json").read_bytes()
        self.chapter.write_text(self.chapter.read_text().replace("订单域", "修改标题") +
                                "\n## 另一域\n- 类型: BD\n- ID: LOCAL-B\n")
        self.commit()
        unknown = entity.with_name("LOCAL-B.md")
        unknown.write_text("人工文件")
        self.cli("build", fail=True)
        self.assertEqual(entity.read_bytes(), original)
        self.assertEqual(unknown.read_text(), "人工文件")
        unknown.rename(self.out / "notes")
        self.cli("build")
        before = (self.out / "index.json").read_bytes()
        self.cli("build", commit=a, fail=True)
        self.assertEqual((self.out / "index.json").read_bytes(), before)
        self.assertNotEqual(first_index, before)
        self.assertEqual((self.out / "notes").read_text(), "人工文件")
        entity.write_text("人工修订")
        self.cli("build", fail=True)
        self.cli("export", fail=True)
        self.assertEqual(entity.read_text(), "人工修订")
        self.assertIn("修改标题", self.cli("query", "--id", "LOCAL-A")["entities"]["LOCAL-A"]["title"])

    def test_moved_split_duplicate_and_broken_reference(self):
        first = self.chapter.read_text()
        self.chapter.write_text(first + "\n## 另一域\n- 类型: BD\n- ID: LOCAL-B\n")
        self.commit()
        previous = self.cli("build")
        other = self.chapter.with_name("other.md")
        other.write_text(first.replace("订单域", "新标题"))
        self.commit()
        self.cli("build", fail=True)
        self.chapter.write_text("## 另一域\n- 类型: BD\n- ID: LOCAL-B\n")
        self.commit()
        current = self.cli("build")
        self.assertEqual(previous["entities"].keys(), current["entities"].keys())
        self.assertNotIn("enterprise/knowledge/business/BD/LOCAL-B.md", current["changed"])
        other.write_text(other.read_text() + SOLUTION +
                         "## 产品线\n- 类型: PL\n- ID: PL-A\n- 宿主: BS-A\n"
                         "## 系统\n- 类型: SYS\n- ID: SYS-A\n- 宿主: BS-A\n"
                         "## 产品\n- 类型: PD\n- ID: PD-A\n- 宿主: SYS-A\n- 关系 line: PL-A\n"
                         "## 上下文\n- 类型: BC\n- ID: BC-A\n- 宿主: SYS-A\n"
                         "## 应用\n- 类型: APP\n- ID: APP-A\n- 宿主: SYS-A\n"
                         "## 服务\n- 类型: MS\n- ID: MS-A\n- 宿主: APP-A\n- 关系 context: BC-A\n")
        self.commit()
        self.cli("validate")
        other.write_text(other.read_text() +
                         "## 领域对象\n- 类型: DE\n- ID: DE-X\n- 宿主: APP-A\n- 关系 parent: AGG-X\n")
        self.commit()
        self.assertIn("AGG-X", self.cli("export", fail=True)["error"])

    def test_protect_source_and_uncommitted_deletion(self):
        self.commit()
        self.cli("build")
        self.git("add", "derived")
        self.git("-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-qm", "derived")
        entity = self.out / "enterprise/knowledge/business/BD/LOCAL-A.md"
        entity.rename(self.out / "moved")
        self.cli("build", fail=True)
        self.assertFalse(entity.exists())
        self.out = self.root
        self.cli("build", fail=True)
        self.assertFalse((self.root / "index.json").exists())

    def test_branch_is_explicit_and_query_cannot_write(self):
        rev = self.commit()
        self.git("switch", "-qc", "draft")
        self.chapter.write_text("## 未合并\n- 类型: BD\n- ID: LOCAL-X\n")
        self.commit()
        self.assertEqual(self.cli("query", "--id", "LOCAL-A")["commit"], rev)
        self.assertFalse(self.out.exists())
        self.cli("build", commit=rev[:8], fail=True)
        self.assertFalse(self.out.exists())

    def test_symlink_parent_and_changed_index_are_not_overwritten(self):
        self.commit()
        self.out.mkdir()
        (self.out / "enterprise").symlink_to(self.root, target_is_directory=True)
        self.cli("build", fail=True)
        self.assertFalse((self.out / "templates.json").exists())
        self.out = self.repo / "another"
        self.cli("build")
        index = self.out / "index.json"
        index.write_text("{}")
        self.cli("build", fail=True)
        self.assertEqual(index.read_text(), "{}")


class FederatedChapters(ChapterLibrary):
    """B40 / I03. Only committed chapters are visible. No execution is attested."""
    target = ("--model", "definitions-2")
    layers = ("enterprise", "business", "system", "application")

    def setUp(self):
        super().setUp()
        for layer in self.layers:
            shutil.copytree(AGENT.parent / "examples/ecommerce" / layer / "knowledge",
                            self.root / layer / "knowledge")
        self.root = self.root / "business"
        self.rev = self.commit()

    def peers(self, rev):
        return [arg for layer in self.layers if layer != "business"
                for arg in ("--upstream", f"{self.root.parent / layer}@{rev}")]

    def query(self, key, rev):
        return self.cli("query", *self.target, *self.peers(rev), "--id", key,
                        skill="ontology", commit=rev)

    def test_b40_one_sided_cancel_path_in_both_directions(self):
        path = ["APP-ORDER/MS-ORDER/API-CANCEL", "UC-CANCEL", "FT-CANCEL",
                "PD-ORDER", "PL-ORDER", "BS-EXAMPLE"]
        verbs = ["maps_to", "belongs_to", "belongs_to", "line", "belongs_to"]
        graph = {}
        for key in path:
            result = self.query(key, self.rev)
            self.assertEqual(result["runtime"], "UNVERIFIED")
            self.assertEqual(result["scope"]["unknown"], [])
            self.assertEqual({(p["library"], p["commit"]) for p in result["scope"]["visible"]},
                             {(f"library/{layer}/", self.rev) for layer in self.layers})
            self.assertEqual(list(result["entities"]), [key])
            graph[key] = result["entities"][key]
        for source, verb, target in zip(path, verbs, path[1:]):
            self.assertIn([verb, target], graph[source]["edges"])
            self.assertIn([verb, source], graph[target]["incoming"])
        self.assertFalse(self.out.exists())

    def test_unreachable_implementation_is_unknown_even_after_a_full_build(self):
        args = (*self.target, *self.peers(self.rev))
        self.cli("build", *args)
        index = self.out / "index.json"
        before = index.read_bytes()
        app = self.root.parent / "application"
        app.rename(self.repo / "offline")
        result = self.query("UC-CANCEL", self.rev)
        self.assertEqual(result["scope"]["unknown"], [
            dict(library=str(app), commit=self.rev, status="UNVERIFIED")])
        self.assertEqual(len(result["scope"]["visible"]), 3)
        self.assertEqual(result["validation"], "partial")
        self.assertIn(["uses", "AC-CANCEL"], result["entities"]["UC-CANCEL"]["edges"])
        self.assertNotIn("API-CANCEL", json.dumps(result["entities"]))
        missing = self.query("APP-ORDER/MS-ORDER/API-CANCEL", self.rev)
        self.assertEqual(missing["entities"], {})
        self.assertEqual(missing["status"], "UNVERIFIED")
        for action in ("build", "export"):
            self.assertIn("UNVERIFIED", self.cli(action, *args, fail=True)["error"])
        self.assertEqual(index.read_bytes(), before)


    def test_reverse_navigation_and_export_use_the_same_chapter_revision(self):
        from modules.core.foundation.common.markdown import parse_markdown
        from modules.knowledge.instance.document import parse_document

        built = self.cli("build", *self.target, *self.peers(self.rev))
        product = self.out / built["entities"]["PL-ORDER"]["path"]
        self.assertEqual({p.relative_to(self.out).as_posix() for p in self.out.rglob("*.md")},
                         {e["path"] for e in built["entities"].values()})
        metadata, body, _ = parse_document(product.read_text())
        profile = metadata["ontology"]
        self.assertEqual((profile["id"], profile["type"], profile["title"]),
                         ("PL-ORDER", "Product Line", "订单产品线"))
        self.assertEqual(profile["tags"], ["product", "PL"])
        self.assertTrue({"timestamp", "description", "hierarchy"} <= profile.keys())
        sections = parse_markdown(body.encode())["sections"]
        self.assertEqual([s["heading"] for s in sections if s["level"] == 2],
                         ["关系", "跨视角", "详细说明"])
        self.assertIn("PD-ORDER", body.split("## 跨视角")[0])
        self.assertIn("BS-EXAMPLE", body.split("## 跨视角")[1].split("## 详细说明")[0])
        product.write_text(product.read_text().replace("<!-- manual:end -->", "人工备注\n<!-- manual:end -->"))
        chapter = self.root / "knowledge/product/chapters/line.md"
        chapter.write_text(chapter.read_text().replace("订单产品线", "新订单产品线"))
        rev = self.commit()
        chapter.write_text("## 未提交")
        latest = self.query("PL-ORDER", rev)
        self.assertEqual(latest["entities"]["PL-ORDER"]["title"], "新订单产品线")
        self.assertIn("index.json", latest["changed"])
        args = (*self.target, *self.peers(rev))
        index = self.cli("index", *args, skill="index", commit=rev)
        self.assertEqual(index["entities"]["PL-ORDER"], latest["entities"]["PL-ORDER"])
        self.cli("export", *args, skill="ontology", commit=rev, fail=True)
        self.assertEqual(self.query("PL-ORDER", self.rev)["changed"], [])
        self.cli("build", *args, commit=rev)
        self.assertIn("人工备注", product.read_text())
        self.assertEqual(self.cli("export", *args, skill="ontology", commit=rev)["changed"], [])


class Rebuild(ChapterLibrary):
    target = ("--model", "definitions-2")

    def setUp(self):
        super().setUp()
        self.chapter.write_text(SOLUTION + """## 办理
- 类型: ACT
- ID: ACT-A
- 宿主: BS-A
- 属性 result: 已登记
## 申请
- 类型: BP
- ID: BP-A
- 宿主: BS-A
```yaml knowledge
attributes:
  activities:
    - {local_id: POS-FIRST, activity: ACT-A}
```
## 产品线
- 类型: PL
- ID: PL-A
- 宿主: BS-A
""")
        self.service = self.chapter.with_name("service.md")
        self.service.write_text("""## 系统
- 类型: SYS
- ID: SYS-A
- 宿主: BS-A
## 产品
- 类型: PD
- ID: PD-A
- 宿主: SYS-A
- 关系 line: PL-A
## 上下文
- 类型: BC
- ID: BC-A
- 宿主: SYS-A
## 应用
- 类型: APP
- ID: APP-A
- 宿主: SYS-A
## 服务
- 类型: MS
- ID: MS-A
- 宿主: APP-A
- 关系 context: BC-A
## 执行
- 类型: AS
- ID: AS-A
- 宿主: APP-A/MS-A
- 关系 implements_to: AC-A
""")
        self.capability = self.chapter.with_name("accept.md")
        self.capability.write_bytes((
            "## 登记能力\r\n- 类型: AC\r\n- ID: AC-A\r\n- 宿主: APP-A/MS-A\r\n"
            "\n| 条款 | 条件 | 可观察结果 |\n| --- | --- | --- |\n| C01 | 重放 | 返回原单号 |\n"
            "```yaml knowledge\nbindings:\n"
            "  - {path: proof.json, field: count, scope: 重放, unit: 单, max: 1}\n```\n\n"
        ).encode())
        self.proof = self.root / "proof.json"
        self.proof.write_text('{"count":1}')
        self.rev = self.commit()

    def test_b34_empty_output_matches_accepted_sections(self):
        self.out.mkdir()
        self.proof.write_text('{"count":9}')
        result = self.cli("build", *self.target, commit=self.rev)
        index = json.loads((self.out / "index.json").read_bytes())
        self.assertEqual((self.rev, "definitions-2", "full"),
                         (index["commit"], index["model"], index["validation"]))
        graph = index["entities"]
        self.assertEqual(result["entities"], graph)
        self.assertEqual(set(graph), {"BS-A", "BP-A", "ACT-A", "PL-A", "SYS-A", "PD-A", "BC-A",
                                      "APP-A", "APP-A/MS-A", "AC-A", "APP-A/MS-A/AS-A"})
        self.assertEqual(graph["ACT-A"]["declaration"]["attributes"], {"result": "已登记"})
        self.assertEqual(graph["BP-A"]["positions"], {"POS-FIRST": {"activity": "ACT-A"}})
        self.assertIn(["line", "PL-A"], graph["PD-A"]["edges"])
        ac = graph["AC-A"]
        self.assertEqual(ac["incoming"], [["implements_to", "APP-A/MS-A/AS-A"]])
        self.assertEqual(ac["clauses"], {"C01": "重放 | 返回原单号"})
        self.assertEqual(ac["evidence"], [dict(status="满足", value=1, binding=dict(
            path="proof.json", field="count", scope="重放", unit="单", max=1))])
        self.assertEqual(ac["source"].encode(), self.capability.read_bytes())
        self.assertIn(self.capability.read_bytes(), (self.out / ac["path"]).read_bytes())
        self.assertIn("EP", json.loads((self.out / "templates.json").read_bytes()))

    def snapshot(self):
        return {file.relative_to(self.out): (file.read_bytes(), file.stat().st_mtime_ns)
                for file in self.out.rglob("*") if file.is_file()}

    def test_b35_repeat_and_b36_move_preserve_local_ids_and_manual_notes(self):
        first = self.cli("build", *self.target, commit=self.rev)["entities"]
        before = self.snapshot()
        self.assertEqual(self.cli("build", *self.target, commit=self.rev)["changed"], [])
        self.assertEqual(before, self.snapshot())
        original = self.out
        self.out = self.repo / "fresh"
        self.cli("build", *self.target, commit=self.rev)
        self.assertEqual({p: data for p, (data, _) in before.items()},
                         {p: data for p, (data, _) in self.snapshot().items()})
        self.out = original
        entity = self.out / first["AC-A"]["path"]
        end = b"<!-- manual:end -->"
        notes = "复核记录  \r\n外部依据待补。\n".encode()
        self.assertIn(end, entity.read_bytes())
        entity.write_bytes(entity.read_bytes().replace(end, notes + end))
        renamed = self.chapter.with_name("new.md")
        self.chapter.rename(renamed)
        relocated = self.capability.parent / "part/terms.md"
        relocated.parent.mkdir()
        self.capability.rename(relocated)
        relocated.write_bytes(relocated.read_bytes().replace("登记能力".encode(), "登记约束".encode()))
        rev = self.commit()
        moved = self.cli("build", *self.target, commit=rev)["entities"]
        self.assertEqual(moved.keys(), first.keys())
        for key in first:
            for field in ("declaration", "edges", "incoming", "clauses", "evidence", "path"):
                self.assertEqual(first[key][field], moved[key][field], (key, field))
        self.assertEqual(moved["BP-A"]["positions"], first["BP-A"]["positions"])
        self.assertEqual(moved["AC-A"]["chapter"], "knowledge/business/chapters/part/terms.md")
        self.assertIn(relocated.read_bytes(), entity.read_bytes())
        self.assertIn(notes + end, entity.read_bytes())
        for action in ("build", "validate", "export"):
            self.assertEqual(self.cli(action, *self.target, commit=rev)["changed"], [])
        entity.write_bytes(entity.read_bytes().replace(b"C01", b"C99"))
        damaged = self.snapshot()
        self.cli("build", *self.target, fail=True)
        self.assertEqual(damaged, self.snapshot())

    def test_b39_missing_chapter_blocks_write_until_restored(self):
        spare = self.chapter.with_name("spare.md")
        spare.write_text("## 备用域\n- 类型: BD\n- ID: BD-X\n")
        self.commit()
        self.cli("build", *self.target)
        before = self.snapshot()
        hidden = self.root / "spare.md"
        spare.rename(hidden)
        self.commit()
        self.assertIn("不能推断删除", self.cli("build", *self.target, fail=True)["error"])
        self.assertEqual(before, self.snapshot())
        self.cli("export", *self.target, fail=True)
        hidden.rename(spare)
        self.commit()
        self.assertIn("BD-X", self.cli("build", *self.target)["entities"])

    def test_compare_consumers_block_in_place_switch_and_restore_old_references(self):
        old_text = self.chapter.read_text().replace("activities:", "steps:").replace("- 属性 result:", "结果:")
        self.chapter.write_text(old_text)
        old = self.commit()
        legacy = self.cli("build", commit=old)["entities"]
        previous = self.snapshot()
        original = self.out
        self.out = self.repo / "isolated"
        target = self.cli("build", *self.target, commit=self.rev)["entities"]
        self.assertEqual(legacy.keys(), target.keys())
        self.assertEqual(legacy["BP-A"]["declaration"]["attributes"]["steps"],
                         target["BP-A"]["declaration"]["attributes"]["activities"])
        for key in legacy:
            for field in ("edges", "incoming", "body", "evidence"):
                if key not in {"BP-A", "ACT-A"} or field != "body":
                    self.assertEqual(legacy[key][field], target[key][field], (key, field))
        for skill, action in (("index", "index"), ("ontology", "validate")):
            self.assertEqual(self.cli(action, *self.target, skill=skill, commit=self.rev)["entities"], target)
        self.out = original
        self.cli("build", *self.target, commit=self.rev, fail=True)
        self.assertEqual(previous, self.snapshot())
        restored = self.cli("export", skill="ontology", commit=old)
        self.assertEqual(restored["entities"], legacy)
        self.assertEqual(restored["changed"], [])
        self.assertIn(["implements_to", "AC-A"], legacy["APP-A/MS-A/AS-A"]["edges"])

    def test_retired_id_cannot_return_in_an_empty_or_existing_build(self):
        retired = ("--retired", "BD-OLD")
        self.cli("build", *self.target, *retired)
        before = self.snapshot()
        self.chapter.write_text(self.chapter.read_text() + "## 新域\n- 类型: BD\n- ID: BD-OLD\n")
        self.commit()
        self.assertIn("退役", self.cli("build", *self.target, fail=True)["error"])
        self.assertEqual(before, self.snapshot())
        self.out = self.repo / "fresh"
        for key in ("BD-OLD", "BP-A#POS-FIRST", "AC-A#C01"):
            error = self.cli("build", *self.target, "--retired", key, fail=True)
            self.assertIn("退役", error["error"])
        self.assertFalse(self.out.exists())
