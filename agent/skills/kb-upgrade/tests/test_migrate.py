"""Internal migration rehearsal and shipped chapter build integration."""
from importlib import import_module
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

preview = import_module("skills.kb-upgrade.scripts.migrate").preview
SKILL = Path(__file__).resolve().parents[1]
ROOT = SKILL.parents[2]
EXAMPLE = ROOT / "examples/ecommerce"


class Migration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.old = self.base / "old"
        self.old.mkdir()
        self.template = self.base / "template"
        self.template.mkdir()
        self.review = self.base / "review.json"
        self.review.write_text("{}")

    def migrate(self, error=None, version="v2"):
        options = dict(library=self.old, source=self.template, version=version, review_path=self.review)
        if error:
            with self.assertRaisesRegex(ValueError, error):
                preview(**options)
            return
        return json.loads(json.dumps(preview(**options)))

    def test_sample_provenance_change_and_reference(self):
        for name in ("ordinary.md", "edited.md", "used.md"):
            (self.template / name).write_text("原样")
        shutil.copytree(self.template, self.old, dirs_exist_ok=True)
        (self.old / "edited.md").write_text("本地事实")
        (self.old / "EXAMPLE.md").write_text("[依赖](used.md)")
        report = self.migrate()
        self.assertEqual(report["samples"], {"ordinary.md": "清理候选", "edited.md": "迁移",
                                              "used.md": "保留", "EXAMPLE.md": "保留"})
        self.assertNotIn("candidate", report)
        self.assertTrue((self.old / "ordinary.md").exists())
        self.migrate("版本", "unknown")

    def test_nine_assignments_from_actual_entities_and_bidirectional_review(self):
        old_bs = self.old / "knowledge/business/BS"
        old_bs.mkdir(parents=True)
        for path in (ROOT / "enterprise/knowledge/business/BS").glob("*.md"):
            shutil.copy(path, old_bs)
        domain = self.old / "knowledge/business/BD/BD-A.md"
        domain.parent.mkdir()
        domain.write_text("## 零售\n- 类型: BU\n- ID: BU-EXAMPLE\n```yaml knowledge\nattributes: {independent: true}\n```\n"
            "## 订单\n- 类型: BD\n- ID: BD-A\n" + "".join(
                f"## {key}\n- 类型: EC\n- ID: EC-{key}\n- 关系 domain: BD-A\n"
                for key in ("EXAMPLE", "DELIVERY", "SIGN", "PLATFORM")))
        config = self.old / ".docsconfig"
        config.write_text("MODEL_VERSION=v2\nBASELINE_COMMIT=old\n")
        self.review.write_text(json.dumps({"enterprise_parent": "示例零售集团"}))
        before = {p: p.read_bytes() for p in self.old.rglob("*") if p.is_file()}
        plan = self.migrate()
        self.assertNotIn("candidate", plan)
        from modules.knowledge.ontology.model.profile import parse_ontology_profile
        originals = [parse_ontology_profile(p.read_text()) for p in old_bs.glob("BS-*.md")]
        expected = [dict(bs=p.id, owner=p.responsibility_org, **item)
                    for p in originals for item in json.loads(p.ec_assignments)]
        self.assertCountEqual(plan["allocations"], expected)
        self.assertEqual(len(plan["allocations"]), 9)
        self.assertEqual(sum(x["role"] == "使用" for x in plan["allocations"]), 3)
        text = plan["draft"]["knowledge/business/BS/BS-EXAMPLE.md"]
        self.assertIn("交易仅订阅通知", text)
        self.assertIn("订单组", text)
        self.assertIn("交易中心", text)
        self.assertIn("买家", text)
        self.assertNotIn("consumer", text)
        self.review.write_text(json.dumps({"enterprise_parent": "示例零售集团", "digest": plan["digest"], "checked": plan["draft"]}))
        self.assertNotIn("candidate", self.migrate())
        review = dict(verdict="pass", reviewer="模拟复核", enterprise_parent="示例零售集团", digest=plan["digest"], checked=plan["draft"],
                      decisions={k: dict(forward="核实旧文、例外与职责", reverse="逐项核对分配依据")
                                 for k in plan["draft"]})
        self.review.write_text(json.dumps(review))
        result = self.migrate()
        self.assertIn("candidate", result)
        self.assertEqual(len(result["candidate"]["index"]["entities"]), 10)
        rebuilt = self.rebuild(result["candidate"], single=True)
        self.assertIn("BD-A", rebuilt)
        for source in originals:
            text_body = (old_bs / (source.id + ".md")).read_text().split("## 详细说明\n")[1]
            self.assertTrue(plan["draft"]["knowledge/business/BS/" + source.id + ".md"].endswith(text_body))
        for row in expected:
            entity = rebuilt[row["bs"]]
            attrs = entity["declaration"]["attributes"]
            self.assertEqual(attrs["owner"], row["owner"])
            if row["role"] == "使用":
                self.assertIn(" · ".join(row[k] for k in ("ec", "organization", "scope",
                                                         "service_users", "requirement")), entity["body"])
                self.assertNotIn(["consumer", row["ec"]], entity["edges"])
            else:
                self.assertIn(dict(capability=row["ec"], organization=row["owner"],
                                   role={"主责": "primary", "协同": "collaborator"}[row["role"]],
                                   team=row["organization"], customer=row["service_users"],
                                   scope=row["scope"], requirements=row["requirement"]), attrs["allocations"])
        for bad in (text.replace("交易仅订阅通知", ""), text + "交易发送通知",
                    text.replace("买家", "平台"), text.replace("订单组", "交易中心")):
            review["checked"]["knowledge/business/BS/BS-EXAMPLE.md"] = bad
            self.review.write_text(json.dumps(review))
            self.assertIn("knowledge/business/BS/BS-EXAMPLE.md", self.migrate()["differences"])
        self.assertEqual(before, {p: p.read_bytes() for p in self.old.rglob("*") if p.is_file()})
        config.write_text("MODEL_VERSION=v2\nBASELINE_COMMIT=changed\n")
        self.assertNotEqual(plan["digest"], self.migrate()["digest"])
        path = old_bs / "BS-TECH.md"
        path.write_text(path.read_text().replace("  title:", "  planning_status: 已规划\n  title:"))
        self.migrate("字段")

    def test_four_layer_migration_matches_clean_rebuild(self):
        shutil.copytree(EXAMPLE, self.old, dirs_exist_ok=True)
        system = self.old / "system/knowledge/data/chapters/store.md"
        system.write_text("## 订单库\n- 类型: DS\n- ID: DS-ORDER\n- 宿主: SYS-ORDER\n"
                          "> 引文：DS 是旧称。\n历史：曾称 DS。\n\n现用 DS 保存订单。\n")
        app = self.old / "application/knowledge/data/chapters/storage.md"
        app.write_text("## 订单表\n- 类型: TBL\n- ID: DS-ROW\n- 宿主: APP-ORDER\n"
                       "- 关系 store_ref: DS-ORDER\n- 关系 carries: ENT-ORDER\n"
                       "## 订单快照\n- 类型: PDS\n- ID: DS-CACHE\n- 宿主: APP-ORDER\n"
                       "- 关系 carries: ENT-ORDER\n")
        uc = self.old / "system/knowledge/product/chapters/cancel.md"
        uc.write_text(uc.read_text() + "- 关系 behaviors: AB-CANCEL\n")
        ec = self.old / "enterprise/knowledge/business/chapters/domain.md"
        ec.write_text(ec.read_text().replace("domain: BD-EXAMPLE", "domain: BSD-EXAMPLE"))
        mapping = {"rewrite": {"system/knowledge/data/chapters/store.md":
                   {"现用 DS 保存订单。": "现用 DB 保存订单。"}}}
        self.review.write_text(json.dumps(mapping))
        plan = self.migrate()
        expected = {p.relative_to(EXAMPLE).as_posix(): p.read_text() for p in EXAMPLE.rglob("*.md")}
        self.assertEqual(plan["draft"], expected)
        mapping.update(verdict="pass", reviewer="模拟复核", digest=plan["digest"], checked=expected, decisions={
            k: dict(forward="核实取消和数据责任", reverse="对照旧章及迁移映射") for k in expected})
        self.review.write_text(json.dumps(mapping))
        candidate = self.migrate()["candidate"]
        graph = candidate["graph"]
        self.assertEqual(graph["DS-ORDER"]["type"], "DB")
        self.assertEqual(graph["DS-CACHE"]["type"], "DS")
        self.assertEqual(graph["DS-ROW"]["type"], "DS")
        self.assertIn(["domain", "BD-EXAMPLE"], graph["EC-SIGN"]["edges"])
        self.assertNotIn(["behaviors", "AB-CANCEL"], graph["UC-CANCEL"]["edges"])
        rebuilt = self.rebuild(candidate)
        self.assertEqual(rebuilt["DS-ROW"]["declaration"]["attributes"]["subtype"], "TBL")
        # An already supplemented application DS has the same type spelling as the old store.
        app.write_text(app.read_text().replace("类型: PDS", "类型: DS"))
        self.assertEqual(self.migrate()["draft"], expected)
        self.assertNotIn("candidate", self.migrate())
        ac = self.old / "system/knowledge/application/chapters/order.md"
        ac.write_text(ac.read_text().replace("- 关系 behaviors: AB-CANCEL\n", ""))
        self.migrate("替代路径")
        self.assertIn("- 关系 behaviors: AB-CANCEL", uc.read_text())

    def rebuild(self, candidate, single=False):
        graph = candidate["graph"]
        work = self.base / "rebuilt"
        for name, text in candidate["chapters"].items():
            path = work / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        subprocess.run(["git", "init", "-qb", "main"], cwd=work, check=True)
        subprocess.run(["git", "add", "."], cwd=work, check=True)
        subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=t@example.org",
                        "commit", "-qm", "example"], cwd=work, check=True)
        pin = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=work, text=True).strip()
        layers = ["."] if single else ["enterprise", "business", "system", "application"]
        rebuilt = {}
        for layer in layers:
            output = self.base / "derived" / layer
            queries = [key for key, item in graph.items() if item["type"] == "BS"] if single else [None]
            for action, key in [("build", None), ("index", None), *(("query", q) for q in queries)]:
                cmd = [sys.executable, "-B", ROOT / "agent/skills/kn-build/scripts/build.py",
                       "chapters", action, "--root", work / layer, "--output", output, "--commit", pin]
                if action == "query":
                    key = key or next(iter(entities))
                    cmd.extend(["--id", key])
                for other in layers:
                    if other != layer:
                        cmd.extend(["--upstream", f"{work / other}@{pin}"])
                result = subprocess.run(cmd, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                entities = json.loads(result.stdout)["entities"]
                index = json.loads((output / "index.json").read_bytes())["entities"]
                self.assertEqual(entities, {key: index[key]} if action == "query" else index)
                rebuilt.update(entities)
        self.assertEqual(set(rebuilt), set(graph))
        for key, item in graph.items():
            self.assertEqual({k: rebuilt[key][k] for k in item}, item)
            indexed = candidate["index"]["entities"][key]
            prefix = "" if single else indexed["layer"] + "/"
            self.assertEqual(indexed["chapter"], prefix + rebuilt[key]["chapter"])
            self.assertEqual(dict(indexed, chapter=rebuilt[key]["chapter"]), rebuilt[key])
        return rebuilt

    def test_path_collision_stops_before_delivery(self):
        for directory, key in (("BD", "BD-A"), ("chapters", "BD-B")):
            path = self.old / "knowledge/business" / directory / "orders.md"
            path.parent.mkdir(parents=True)
            path.write_text(f"## 订单域\n- 类型: BD\n- ID: {key}\n")
        self.migrate("碰撞")

    def test_declared_identity_moves_only_rewrite_active_references(self):
        path = self.old / "local.md"
        path.write_text("## 根域\n- 类型: BD\n- ID: BD-OLD\n曾用名：BD-OLD\n"
                        "## 子域\n- 类型: BD\n- ID: BD-SUB\n- 关系 parent: BD-OLD\n")
        shutil.copy(path, self.template)
        (self.old / "notes.md").write_text("参见 BD-OLD")
        self.review.write_text(json.dumps({"moves": {"BD-OLD": "BD-NEW"}}))
        result = self.migrate()
        self.assertEqual(result["samples"]["local.md"], "保留")
        text = result["draft"]["local.md"]
        self.assertIn("- ID: BD-NEW", text)
        self.assertIn("- 关系 parent: BD-NEW", text)
        self.assertIn("曾用名：BD-OLD", text)
        self.review.write_text(json.dumps({"moves": {"BD-OLD": "BD-SUB"}}))
        self.migrate("身份")
        self.review.write_text("{}")
        path.write_text(path.read_text().replace("parent: BD-OLD", "parent: 曾用名"))
        self.migrate("引用")

    def test_guarded_source_and_protected_quotes(self):
        path = self.old / "source.md"
        path.write_text("## 订单域\n- 类型: BD\n- ID: BD-A\n> 引文：DS\n历史：DS\n")
        for line in ("> 引文：DS", "历史：DS"):
            self.review.write_text(json.dumps({"rewrite": {"source.md": {line: "DB"}}}))
            self.migrate("叙事")
        self.review.write_text("{}")
        (self.old / ".docsconfig").write_text("MODEL_VERSION=definitions-1\n")
        self.migrate("版本")

    def test_dangling_markdown_and_unconfirmed_domain_stop_delivery(self):
        path = self.old / "facts.md"
        path.write_text("## 订单域\n- 类型: BD\n- ID: BD-A\n[证据](missing.md)\n")
        self.migrate("导航目标缺失")
        path.write_text("## 子域\n- 类型: BSD\n- ID: BSD-X\n- 关系 domain: BD-A\n")
        self.migrate("BS 与 BD")

    def test_review_is_bound_to_config_references_and_preserved_text(self):
        chapter = self.old / "facts.md"
        chapter.write_text("## 订单域\n- 类型: BD\n- ID: BD-A\n交易仅订阅通知。\n")
        refs = self.old / "knowledge-links.yaml"
        refs.write_text("links: []")
        plan = self.migrate()
        report = dict(digest=plan["digest"], checked={"facts.md": chapter.read_text()},
                      decisions={"facts.md": dict(forward="通知边界未遗漏", reverse="无新增")},
                      verdict="blocked", reviewer="复核人")
        self.review.write_text(json.dumps(report))
        self.assertNotIn("candidate", self.migrate())
        report["verdict"] = "pass"
        self.review.write_text(json.dumps(report))
        self.assertIn("candidate", self.migrate())
        refs.write_text("links: [] # 外改")
        self.assertNotIn("candidate", self.migrate())
        self.assertEqual(refs.read_text(), "links: [] # 外改")
        self.review.write_text(json.dumps({"rewrite": {"facts.md": {"交易仅订阅通知。": "交易可发送通知。"}}}))
        self.migrate("叙事")

    def test_inline_quotes_and_code_are_immutable_during_narrative_review(self):
        line = '当前 DS，原文「DS」。代码 `DS`、``DS ` x``，另见“DS”和 "DS"。'
        (self.old / "facts.md").write_text("## 订单域\n- 类型: BD\n- ID: BD-A\n" + line + "\n")
        for wrong in (line.replace("DS", "DB"), line.replace("`DS`", "`DB`"),
                      line.replace("「DS」", "「DB」")):
            self.review.write_text(json.dumps({"rewrite": {"facts.md": {line: wrong}}}))
            self.migrate("叙事")
        right = line.replace("当前 DS", "当前 DB")
        self.review.write_text(json.dumps({"rewrite": {"facts.md": {line: right}}}))
        self.assertEqual(self.migrate()["draft"]["facts.md"].splitlines()[-1], right)

    def test_rehearsal_is_not_a_public_command_or_installable_script(self):
        import yaml
        cli = [sys.executable, "-B", SKILL / "scripts/upgrade.py"]
        help_text = subprocess.check_output([*cli, "--help"], text=True)
        self.assertNotIn("migrate", help_text)
        self.assertEqual(subprocess.run([*cli, "migrate"], capture_output=True).returncode, 2)
        distribution = yaml.safe_load((SKILL / "manifest.yaml").read_text())["distribution"]
        self.assertNotIn("scripts/migrate.py", distribution["include"])
        self.assertIn("scripts/migrate.py", distribution["dev"])
        self.assertNotIn("upgrade.py migrate", (SKILL / "references/workflow.md").read_text())

    def test_file_ancestor_collision_in_either_order_and_case(self):
        for directory, ancestor in (("BD", "BD-A.md"), ("legacy", "bd-a.MD")):
            with self.subTest(directory=directory), tempfile.TemporaryDirectory() as root:
                library = Path(root)
                for rel, key in ((f"{directory}/BD-A.md", "BD-A"),
                                 (f"chapters/{ancestor}/子.md", "BD-B")):
                    path = library / "knowledge/business" / rel
                    path.parent.mkdir(parents=True)
                    path.write_text(f"## 域\n- 类型: BD\n- ID: {key}\n")
                with self.assertRaisesRegex(ValueError, "碰撞"):
                    preview(library=library, source=self.template, version="v2")

    def test_multiline_quotes_code_fences_and_history_reject_rewrites(self):
        path = self.old / "facts.md"
        header = "## 订单域\n- 类型: BD\n- ID: BD-A\n"
        line = "这里用 DS。"
        self.review.write_text(json.dumps({"rewrite": {"facts.md": {line: "这里用 DB。"}}}))
        for opening, closing in (("原文「", "」"), ("原文“", "”"), ('原文"', '"'),
                                 ("示例 `", "`"), ("示例 ``a `", "``"), ("未闭合「", ""),
                                 ("```text", "```"), ("~~~", "~~~"), ("> 引用", ""),
                                 ("历史：旧版本", ""), ("### 历史记录\n", "### 当前")):
            with self.subTest(opening=opening):
                raw = header + opening + "\n" + line + "\n" + closing + "\n"
                path.write_text(raw)
                self.migrate("叙事|无法唯一")
                self.assertEqual(path.read_text(), raw)
        prefix = header + "### 历史\n旧说明\n\n### 当前\n```text\n「\n```\n历史：保留\n\n"
        path.write_text(prefix + line + "\n")
        self.assertEqual(self.migrate()["draft"]["facts.md"], prefix + "这里用 DB。\n")

    def test_nested_and_ambiguous_quotes_block_the_whole_paragraph(self):
        path = self.old / "facts.md"
        header = "## 订单域\n- 类型: BD\n- ID: BD-A\n\n"
        line = "这里用 DS。"
        self.review.write_text(json.dumps({"rewrite": {"facts.md": {line: "这里用 DB。"}}}))
        for paragraph in ("原文“旧版说“存储”\n这里用 DS。\n”",
                          "原文「旧版说『存储』」\n这里用 DS。",
                          "这里用 DS。\n原文“旧版说“存储””",
                          "原文“存储」\n这里用 DS。\n”",
                          "原文存储”\n这里用 DS。",
                          '原文"旧版说"存储"内容"\n这里用 DS。'):
            with self.subTest(paragraph=paragraph):
                path.write_text(header + paragraph)
                self.migrate("叙事")
        prefix = header + "原文“旧版说“存储””\n\n"
        path.write_text(prefix + line)
        self.assertEqual(self.migrate()["draft"]["facts.md"], prefix + "这里用 DB。")
