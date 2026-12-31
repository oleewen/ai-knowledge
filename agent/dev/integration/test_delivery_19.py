"""B42. Installed tools, disposable publish point, no production data or runtime claims."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from support import isolated_install

ROOT = Path(__file__).resolve().parents[3]


class Delivery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.home = Path(tmp.name).resolve() / "home"
        cls.home.mkdir()
        result = isolated_install(ROOT, cls.home, "kb-install,kn-tag,kn-extract,kn-distill,"
                                  "kn-archive,kn-build,kn-index,kn-ontology")
        if result.returncode:
            raise RuntimeError(result.stderr + result.stdout)
        cls.env = dict(os.environ, HOME=str(cls.home), PYTHONPATH="", PYTHONNOUSERSITE="1")

    def git(self, root, *args):
        return subprocess.check_output(["git", *args], cwd=root, env=self.env, text=True).strip()

    def commit(self, root, message, *extra):
        self.git(root, "add", ".")
        self.git(root, "commit", "-qm", message, *extra)
        return self.git(root, "rev-parse", "HEAD")

    def init(self, root):
        self.git(root, "init", "-qb", "main")
        self.git(root, "config", "user.name", "Test")
        self.git(root, "config", "user.email", "test@example.invalid")

    def cli(self, name, *args, fail=False):
        skill = ("kb-" if name == "install" else "kn-") + name
        script = self.home / ".agents/skills" / skill / "scripts" / (name + ".py")
        result = subprocess.run([sys.executable, "-B", script, *args], cwd=self.home,
                                env=self.env, text=True, capture_output=True)
        self.assertEqual(result.returncode, int(fail), result.stderr + result.stdout)
        return json.loads(result.stdout)

    def apply(self, name, *args):
        plan = self.cli(name, "preview", *args)
        self.assertFalse(plan["writes"])
        return self.cli(name, "apply", *args, "--approve", plan["approval"])

    def test_b42_install_and_seed_exclude_queryable_examples(self):
        source = self.home / "source"
        examples = source / "examples/ecommerce"
        shutil.copytree(ROOT / "examples/ecommerce", examples)
        shutil.copytree(examples / "enterprise", source / "enterprise")
        for layer in ("enterprise", "business", "system", "application"):
            (source / layer).mkdir(exist_ok=True)
            (source / layer / "DESIGN.md").write_text("version: 2026.1230.1\n")
        self.init(source)
        release = self.commit(source, "docs-publish: version 2026.1230.1", "-m", "KB-Cutover: 1")
        query = ("chapters", "query", "--id", "BD-EXAMPLE", "--model", "definitions-2",
                 "--output", self.home / "output")
        control = self.cli("ontology", *query, "--root", examples / "enterprise", "--commit", release)
        self.assertEqual(control["entities"]["BD-EXAMPLE"]["title"], "订单与交付")
        expected = {"DESIGN.md", "INDEX-GUIDE.md", "README.md", "TODO-LIST.md",
                    "knowledge-links.yaml", "knowledge/README.md"}
        expected.update(f"knowledge/{view}/README.md" for view in
                        ("application", "business", "data", "product", "technical"))
        for mode in ("standalone", "seed"):
            repo = self.home / mode
            if mode == "seed":
                shutil.copytree(source / "examples", repo / "examples")
            result = self.apply("install", "--target", repo, "--identity", mode, "--source", source,
                                "--layer", "enterprise", "--repo-dir", mode, "--agent-root", self.home,
                                *(["--seed"] if mode == "seed" else []))
            self.assertEqual(result["commit"], release)
            docs = repo / "docs"
            self.assertEqual({str(p.relative_to(docs)) for p in docs.rglob("*") if p.is_file()}, expected)
            self.assertEqual((docs / "knowledge-links.yaml").read_text(), "links: []\n")
            self.assertEqual({p.name for p in repo.iterdir()},
                             {"docs", ".docsconfig"} | ({"examples"} if mode == "seed" else set()))
            self.init(repo)
            rev = self.commit(repo, "installed")
            missing = self.cli("ontology", *query, "--root", docs, "--commit", rev, fail=True)
            self.assertIn("未找到本库身份 BD-EXAMPLE", missing["error"])

    def test_seven_tools_share_selected_text_and_accepted_revision(self):
        repo = self.home / "pipeline"
        docs = repo / "docs"
        chapter = docs / "knowledge/business/chapters/domain.md"
        overview = docs / "knowledge/overview/domain.md"
        chapter.parent.mkdir(parents=True)
        overview.parent.mkdir()
        chapter.write_text("## 订单域\n- 类型: BD\n- ID: BD-LIVE\n")
        link = "../business/chapters/domain.md#订单域"
        table = ("| 主标题 | 副标题 | 待归档 |\n| --- | --- | --- |\n"
                 f"| 交易 | [订单域]({link}) | [A] 人工待核 |\n")
        overview.write_text(table)
        (docs / "knowledge-links.yaml").write_text(
            "links:\n  - type: child\n    name: orders\n    path: orders\n    dir: docs\n"
            "    repository: https://example.invalid/orders.git\n")
        source = repo / "orders.md"
        fact = "订单 退款 需要复核。"
        source.write_text(fact)
        self.init(repo)
        tagged = self.apply("tag", "--file", overview, "--corpus", source.read_text(),
                            "--keywords", "订单", "--selected", "退款")
        self.assertEqual(tagged["selected"], ["退款"])
        self.assertIn(table, overview.read_text())
        basis = self.commit(repo, "source and selected vocabulary")
        extracted = self.cli("extract", "preview", "--overview", overview, "--sources", source,
                             "--target", link, "--strategy", "keyword")
        self.assertEqual(extracted["keywords"], tagged["selected"])
        candidate, = extracted["candidates"]
        self.assertEqual(candidate["text"], self.git(repo, "show", basis + ":orders.md"))
        distilled = self.apply("distill", "--doc", docs, "--overview", overview,
                               "--source-layer", "business", "--target-layer", "enterprise",
                               "--candidate", f"{link}|{candidate['text']}|business|orders")
        self.assertEqual(distilled["replace_keys"], [link])
        entry = "[U] " + fact
        self.assertIn("[A] 人工待核<br>" + entry, overview.read_text())
        accepted = chapter.read_text() + fact + "\n"
        flags = ("--root", docs, "--basis", basis, "--authorized", "--governance-pass")
        plan = self.cli("archive", "prepare", *flags, "--overview", overview, "--chapter", chapter,
                        "--anchor", "订单域", "--entry", entry, "--content", accepted)
        self.assertIn(entry, self.git(repo, "show", plan["start"] + ":docs/knowledge/overview/domain.md"))
        result = self.cli("archive", "apply", *flags, "--chapter-accepted",
                          "--plan-id", plan["plan_id"], "--approve", plan["approval"])
        self.assertEqual(result["settled"], [entry])
        self.assertIn(table, overview.read_text())
        self.assertNotIn(entry, overview.read_text())
        rev = self.git(repo, "rev-parse", "HEAD")
        chapter.write_text("## 未提交的干扰内容\n")
        out = repo / "derived"
        args = ("--root", docs, "--output", out, "--model", "definitions-2", "--commit", rev)
        built = self.cli("build", "chapters", "build", *args)
        self.assertEqual(list(built["entities"]), ["BD-LIVE"])
        self.assertEqual(built["entities"]["BD-LIVE"]["source"], accepted)
        self.assertIn(fact, (out / built["entities"]["BD-LIVE"]["path"]).read_text())
        for tool, action, extra in (("index", "index", ()), ("ontology", "query", ("--id", "BD-LIVE")),
                                    ("ontology", "export", ())):
            checked = self.cli(tool, "chapters", action, *args, *extra)
            self.assertEqual(checked["changed"], [])
            self.assertEqual(checked["commit"], rev)
            self.assertEqual(checked["model_sha256"], built["model_sha256"])
            self.assertEqual(checked["entities"], built["entities"])
            self.assertEqual(checked["runtime"], "UNVERIFIED")
