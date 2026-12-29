from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from modules.core.development.skills import check_skill


class SkillTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "skills" / "demo"
        self.entry = self.root / "SKILL.md"
        for name in ("references/workflow.md", "references/gates.md", "references/gotchas.md",
                     "agents/openai.yaml", "evals/routing.json"):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("{}")
        (self.root / "manifest.yaml").write_text("""schema: 2
contract: 1.0.0
kind: skill
name: demo
version: 2026.1219.1
dependencies: {}
exports: {entry: SKILL.md}
distribution: {include: [manifest.yaml, SKILL.md, agents/openai.yaml, references], dev: [evals]}
""")
        self.body = """---
name: demo
description: Demo
---
# Demo
## 边界
| 负责 | 不负责 |
| --- | --- |
| 读 | 写 |
## 最短路径
[授权](references/gates.md) [步骤](references/workflow.md)
## 最少输入 / 风险约束
[授权](references/gates.md)
## 产出
预览
"""
        self.entry.write_text(self.body)

    def test_entry(self):
        self.assertEqual(check_skill(self.root), ("skill", "demo"))
        for bad in (self.body + "# Duplicate", self.body.replace("demo", "wrong"), "# Demo",
                    self.body.replace("Demo", "a"*1025), self.body + "\n"*55,
                    self.body.replace("## 产出", "## 其他"), self.body.replace("| 负责", "| X"),
                    self.body.replace("[授权]", "授权"), self.body + "[用例](evals/routing.json)"):
            with self.subTest(body=bad[:80]), self.assertRaises(ValueError):
                self.entry.write_text(bad)
                check_skill(self.root)

    def test_reference_index(self):
        refs = self.root / "references"
        (refs / "domain").mkdir()
        (refs / "domain/detail.md").touch()
        for content in (None, "[入口](workflow.md)"):
            if content:
                (refs / "README.md").write_text(content)
            with self.assertRaises(ValueError):
                check_skill(self.root)
        (refs / "README.md").write_text("\n".join(
            f"[doc]({p.relative_to(refs)})" for p in refs.rglob("*.md") if p.name != "README.md"))
        check_skill(self.root)

    def test_development_files_and_dependencies(self):
        with self.assertRaises(ValueError):
            check_skill(self.root, runtime=True)
        (self.root / "evals/routing.json").unlink()
        (self.root / "evals").rmdir()
        with self.assertRaises(ValueError):
            check_skill(self.root)
        check_skill(self.root, runtime=True)
        manifest = self.root / "manifest.yaml"
        manifest.write_text(manifest.read_text().replace("dependencies: {}",
            'dependencies: {core/example: "[1.0.0, 2.0.0)"}'))
        with self.assertRaisesRegex(ValueError, "manifest|dependency"):
            check_skill(self.root, runtime=True)

        module = self.root.parents[1] / "modules/core/example"
        module.mkdir(parents=True)
        dep = module / "manifest.yaml"
        dep.write_text("kind: module\nname: core/example\nversion: 2026.1218.1\n"
                       "schema: 2\ncontract: 0.9.0\nexports: {guide: guide.md}\n"
                       "distribution: {include: [guide.md]}\n")
        (module / "guide.md").touch()
        with self.assertRaisesRegex(ValueError, "incompatible dependency"):
            check_skill(self.root, runtime=True)
        dep.write_text(dep.read_text().replace("0.9.0", "1.0.0"))
        self.entry.write_text(self.body + "[guide](../../modules/core/example/guide.md)")
        check_skill(self.root, runtime=True)
        (module / "private.md").touch()
        self.entry.write_text(self.body + "[private](../../modules/core/example/private.md)")
        with self.assertRaisesRegex(ValueError, "external link"):
            check_skill(self.root, runtime=True)

    def test_layout(self):
        for path in ("tools", "contracts", "templates"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                (self.root / path).mkdir()
                check_skill(self.root)
            (self.root / path).rmdir()
        (self.root / "references/gotchas.md").unlink()
        with self.assertRaises(ValueError):
            check_skill(self.root)
