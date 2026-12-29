"""Development-only verification in a disposable HOME and four local repositories."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from importlib import import_module

from modules.knowledge.authoring.authoring import governance
from modules.knowledge.authoring.production.build import chapters
from modules.knowledge.distribution import model, publishing
from modules.knowledge.distribution.library import config
from support import bash5
from test_isolated_skill_install import _install

ROOT = Path(__file__).resolve().parents[3]


fixture = import_module("skills.kb-upgrade.tests.test_federation")
git, commit, LAYERS = fixture.git, fixture.commit, fixture.LAYERS
VIEWS = ("business", "product", "application", "data", "technical")


# The shipped example covers 24 types. Supply the other 19 only in the rehearsal.
SUPPLEMENT = {
    "enterprise/business": """## 订单价值链
- 类型: VC
- ID: VC-A
## 订单流
- 类型: VS
- ID: VS-A
- 关系 chain: VC-A
```yaml knowledge
attributes: {stages: [{local_id: VSS-A, requires: [EC-EXAMPLE]}]}
```
## 渠道
- 类型: BI
- ID: BI-A
- 关系 participants: BS-EXAMPLE
```yaml knowledge
attributes: {dimensions: [channel], transmission: shared}
```
""",
    "enterprise/technical": "## 消息标准\n- 类型: TC\n- ID: TC-A\n- 属性 purpose: standard\n",
    "business/business": """## 订单核查
- 类型: DC
- ID: DC-A
- 宿主: BS-EXAMPLE
- 关系 domain: BSD-EXAMPLE
- 关系 supports: EC-EXAMPLE
## 买家取消
- 类型: SCN
- ID: SCN-A
- 宿主: BS-EXAMPLE
## 撤单
- 类型: BP
- ID: BP-A
- 宿主: BS-EXAMPLE
- 关系 scenario: SCN-A
- 关系 handles: BE-A
```yaml knowledge
attributes: {steps: [{local_id: ST-A, activity: ACT-A}]}
```
## 查订单
- 类型: ACT
- ID: ACT-A
- 宿主: BS-EXAMPLE
- 关系 roles: RR-A
- 关系 primary_domain: DC-A
- 关系 rules: BR-A
## 买家
- 类型: RR
- ID: RR-A
- 宿主: BS-EXAMPLE
## 限本人
- 类型: BR
- ID: BR-A
- 宿主: BS-EXAMPLE
## 取消申请
- 类型: BE
- ID: BE-A
- 宿主: BS-EXAMPLE
""",
    "system/business": "## 申请\n- 类型: EVT\n- ID: EVT-A\n- 宿主: SYS-ORDER\n- 关系 direct: BE-A\n",
    "system/product": """## 订单
- 类型: PM
- ID: PM-A
- 宿主: PD-ORDER
## 权限校验
- 类型: SR
- ID: SR-A
- 宿主: PD-ORDER
- 关系 cases: UC-CANCEL
""",
    "application/business": """## 订单
- 类型: DE
- ID: DE-A
- 宿主: APP-ORDER
- 关系 parent: AGG-ORDER
## 取消原因
- 类型: VO
- ID: VO-A
- 宿主: APP-ORDER
- 关系 context: BC-ORDER
## 取消处理
- 类型: DMS
- ID: DMS-A
- 宿主: APP-ORDER
- 关系 context: BC-ORDER
- 关系 behaviors: AB-CANCEL
""",
    "application/technical": """## 订单存储
- 类型: MW
- ID: MW-A
- 宿主: APP-ORDER
- 属性 platform: cluster
- 关系 stores: DS-ORDER
## 存储组件
- 类型: CMP
- ID: CMP-A
- 宿主: APP-ORDER
- 关系 bindings: MW-A
""",
}


def check(condition, detail):
    if not condition:
        raise AssertionError(detail)


def verify_design(schema):
    design = (ROOT / "DESIGN.md").read_text()
    types = []
    for layer, label in zip(LAYERS, ("企业", "业务", "系统", "应用")):
        row = next(line for line in design.splitlines() if line.startswith(f"| {label} |"))
        cells = row.split(" | ")[1:6]
        local = (ROOT / layer / "DESIGN.md").read_text()
        check(publishing.design_version(local) == "2026.12.10", layer)
        for view, name, cell in zip(VIEWS, "业产应数技", cells, strict=True):
            field = next(line.split(" | ")[1] for line in local.splitlines()
                         if line.startswith("| " + name))
            expected = [] if cell == "—" else cell.split("、")
            check(re.findall(r"[A-Z]+", field) == expected, (layer, field, expected))
            check(schema["types"][layer].get(view, []) == expected, (layer, view))
            types.extend(expected)
    check(len(types) == len(set(types)), types)
    return set(types)


def navigation(docs):
    expected = {"README.md", "DESIGN.md", "INDEX-GUIDE.md", "TODO-LIST.md",
                "knowledge-links.yaml", "knowledge/README.md"}
    expected.update(f"knowledge/{view}/README.md" for view in VIEWS)
    check({str(p.relative_to(docs)) for p in docs.rglob("*") if p.is_file()} == expected, docs)
    check(not any(p.is_symlink() for p in docs.rglob("*")), docs)
    seen, todo = set(), [docs / "README.md"]
    while todo:
        path = todo.pop()
        if path not in seen:
            check(path.is_relative_to(docs), path)
            seen.add(path)
            todo.extend((path.parent / link).resolve()
                        for link in re.findall(r"\]\(([^)]+)\)", path.read_text()))
    check(seen == {docs / name for name in expected}, seen)


@contextmanager
def rehearsal():
    with tempfile.TemporaryDirectory(prefix="kb-rehearsal-") as temp:
        yield Candidate(Path(temp).resolve())


class Candidate:
    def __init__(self, root):
        self.root = root
        self.home = root / "home"
        self.home.mkdir()
        workspace = root / "workspace"
        workspace.mkdir()
        result, _ = _install(bash5(), ROOT / "agent/skills/agent-install/scripts/agent-install.sh",
                             self.home, workspace, "kb-install,kb-upgrade,kn-build,kn-archive")
        if result.returncode:
            raise RuntimeError(result.stdout + result.stderr)
        self.agent = self.home / ".agents"
        self.skills = self.agent / "skills"
        self.upgrade = self.skills / "kb-upgrade/scripts/upgrade.py"
        help_text = self.command(self.upgrade, "--help")
        self.actions = re.search(r"(?m)^  \{([^}]+)\}", help_text)[1].split(",")
        self.internal = [p for p in (self.skills / "kb-upgrade").rglob("*")
                         if p.name in {"migrate.py", "federation.py"}]

    def command(self, script, *args, cwd=None):
        env = dict(os.environ, HOME=str(self.home), PYTHONPATH="", GIT_AUTHOR_NAME="Test",
                   GIT_COMMITTER_NAME="Test", GIT_AUTHOR_EMAIL="test@example.org",
                   GIT_COMMITTER_EMAIL="test@example.org")
        result = subprocess.run([sys.executable, "-B", script, *args], cwd=cwd or self.home,
                                env=env, text=True, capture_output=True, timeout=90)
        if result.returncode:
            raise RuntimeError(result.stdout + result.stderr)
        return result.stdout

    def initialize(self):
        source = self.source = self.root / "source"
        for layer in LAYERS:
            shutil.copytree(ROOT / layer, source / layer, symlinks=True)
        schema = source / model.SCHEMA
        schema.parent.mkdir(parents=True)
        target = json.loads(model.TOOL.read_bytes())
        self.types = verify_design(target)
        # As in test_federation, simulate a prior incompatible path layout.
        # Only the disposable old installer and its source see this fixture.
        legacy = dict(target, version="definitions-99", path="legacy/" + target["path"])
        schema.write_text(json.dumps(legacy))
        old = self.root / "old-agent"
        shutil.copytree(self.agent, old)
        shutil.copyfile(schema, old / model.TOOL.relative_to(ROOT / "agent"))
        git(source, "init", "-qb", "main")
        commit(source, "fixture")
        for serial in (1, 2):
            opts = dict(version=f"2026.1229.{serial}", source=source)
            plan = publishing.preview_publish_library(source, **opts)
            publishing.publish_library(source, **opts, approve=model.digest(plan))
        points = json.loads(self.command(self.upgrade, "list", "--source", source))
        self.versions = [p["version"] for p in points]
        self.release = git(source, "rev-parse", "HEAD")
        check(points[0]["commit"] == self.release, points)
        check("KB-Cutover: 1" in git(source, "log", "-1", "--format=%B", points[1]["commit"]), points)
        installer = old / "skills/kb-install/scripts/install.py"
        self.docs = {}
        for layer in LAYERS:
            repo = self.root / layer
            args = ["--target", repo, "--identity", layer, "--layer", layer, "--source", source,
                    "--repo-dir", layer, "--agent-root", self.home]
            plan = json.loads(self.command(installer, "preview", *args))
            self.command(installer, "apply", *args, "--approve", plan["approval"])
            docs = self.docs[layer] = repo / "docs"
            navigation(docs)
            cfg = config(repo)
            check(cfg["BASELINE_COMMIT"] == cfg["MODEL_COMMIT"] == self.release and
                  cfg["BASELINE_VERSION"] == publishing.design_version((docs / "DESIGN.md").read_text())
                  == "2026.1229.2", cfg)
            git(repo, "init", "-qb", "main")
            commit(repo, "empty")
        schema.write_bytes(model.TOOL.read_bytes())
        self.target = commit(source, "model only")

    def migrate(self):
        preview = import_module("skills.kb-upgrade.scripts.migrate").preview
        old, template = self.root / "legacy", self.root / "template"
        template.mkdir()
        shutil.copytree(fixture.EXAMPLE, old)
        path = old / "application/knowledge/data/chapters/storage.md"
        path.write_text(path.read_text().replace("DS\n- 属性 subtype: TBL", "TBL")
                        .replace("类型: DS\n", "类型: PDS\n"))
        store = old / "system/knowledge/data/chapters/store.md"
        store.write_text(store.read_text().replace("类型: DB", "类型: DS"))
        review = self.root / "review.json"
        review.write_text("{}")
        options = dict(library=old, source=template, version="v2", review_path=review)
        expected = {str(p.relative_to(fixture.EXAMPLE)): p.read_text()
                    for p in fixture.EXAMPLE.rglob("*.md")}
        for scope, text in SUPPLEMENT.items():
            layer, view = scope.split("/")
            name = f"{layer}/knowledge/{view}/chapters/supplement.md"
            expected[name] = text
            (old / name).parent.mkdir(parents=True, exist_ok=True)
            (old / name).write_text(text)
        draft = preview(**options)
        check(draft["draft"] == expected and "candidate" not in draft, "迁移草稿与样例不符")
        review.write_text(json.dumps(dict(verdict="pass", reviewer="模拟复核", digest=draft["digest"],
                                          checked=expected, decisions={
            k: dict(forward="旧声明及例外", reverse="核对电商样例") for k in expected})))
        return json.loads(json.dumps(preview(**options)["candidate"]))

    def admit(self, docs):
        paths = git(docs, "diff", "--cached", "--relative", "--name-only").splitlines()
        review = dict(base=git(docs, "rev-parse", "main"), tree=git(docs, "write-tree"),
                      sources=[("DESIGN.md", chapters.digest((docs / "DESIGN.md").read_bytes()))],
                      scan_scope={level: paths for level in governance.LEVELS}, authorization="演练")
        peers = {self.docs[k]: pin for k, pin in self.pins.items() if self.docs[k] != docs}
        report = chapters.admit(docs, "main", review, kinds=("fact", "relation"), federation=peers)
        check(not report["blind"] and report["affected"], report)

    def write_chapters(self):
        self.candidate = self.migrate()
        self.pins = {}
        for layer, docs in self.docs.items():
            for name, text in self.candidate["chapters"].items():
                if name.startswith(layer + "/"):
                    path = docs / Path(name).relative_to(layer)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(text.replace("交易仅订阅通知。", ""))
            git(docs, "add", ".")
            self.admit(docs)
            self.pins[layer] = commit(docs.parent, "direct")
            if layer == "enterprise":
                self.archive(docs)
                self.pins[layer] = git(docs, "rev-parse", "main")

    def archive(self, docs):
        name = "knowledge/business/chapters/solutions.md"
        content = self.candidate["chapters"]["enterprise/" + name]
        item = "[A] 交易仅订阅通知"
        overview = "knowledge/overview/order.md"
        buffer = docs / overview
        git(docs, "switch", "-qc", "archive")
        buffer.parent.mkdir()
        buffer.write_text("---\ntitle: 示例\n---\n# 示例\n\n"
                          "| 主标题 | 副标题 | 归档业务知识 |\n| --- | --- | --- |\n"
                          f"| 订单 | [交易](../business/chapters/solutions.md#交易) | {item} |\n"
                          "\n### 文档关键词\n```yaml\nkeywords:\n  - 订单\n```\n")
        commit(docs.parent, "overview")

        def archive(action, *args):
            return json.loads(self.command(self.skills / "kn-archive/scripts/archive.py", action,
                              "--root", ".", "--authorized", "--governance-pass", "--basis", "DESIGN.md",
                              *args, cwd=docs))

        plan = archive("prepare", "--overview", overview, "--chapter", name, "--anchor", "交易",
                       "--content", content, "--entry", item)
        result = archive("apply", "--plan-id", plan["plan_id"], "--approve", plan["approval"],
                         "--chapter-accepted")
        check(result["settled"] == [item] and item not in buffer.read_text(), result)
        check("交易仅订阅通知" not in self.query("enterprise", "BS-EXAMPLE")["body"], "草稿泄露")
        git(docs, "switch", "-q", "main")
        git(docs, "merge", "--no-ff", "--no-commit", "archive")
        self.admit(docs)
        commit(docs.parent, "accepted merge")
        check((docs / name).read_text() == content, name)

    def build(self, layer, action, *args):
        peers = [arg for k, pin in self.pins.items() if k != layer
                 for arg in ("--upstream", f"{self.docs[k]}@{pin}")]
        return json.loads(self.command(self.skills / "kn-build/scripts/build.py", "chapters", action,
                          "--root", self.docs[layer], "--branch", "main",
                          "--output", self.root / "output" / layer, *peers, *args))

    def query(self, layer, key):
        return self.build(layer, "query", "--id", key)["entities"][key]

    def rebuild(self):
        graph = {}
        for layer in LAYERS:
            out = self.root / "output" / layer
            check(not out.exists(), out)
            result = self.build(layer, "build")
            index = json.loads((out / "index.json").read_bytes())
            entities = index["entities"]
            check(result["entities"] == entities and index["commit"] == self.pins[layer], layer)
            check(set(json.loads((out / "templates.json").read_bytes())) == self.types, layer)
            paths = {p.relative_to(out).as_posix() for p in out.rglob("*.md")}
            check(len(paths) == len(entities) and paths == {e["path"] for e in entities.values()}, paths)
            for action in ("build", "index", "validate"):
                report = self.build(layer, action)
                check(report["entities"] == entities and not report["changed"], (layer, action))
            check(not graph.keys() & entities.keys(), layer)
            graph.update(entities)
        expected = self.candidate["index"]["entities"]
        check(graph.keys() == expected.keys(), graph.keys() ^ expected.keys())
        for key, item in graph.items():
            check(dict(item, chapter=item["layer"] + "/" + item["chapter"]) == expected[key], key)
            for verb, target in item["edges"]:
                check([verb, key] in graph[target]["incoming"], (key, verb, target))
        return graph

    def switch(self):
        # Reuse the fault harness against our populated repositories, never its seeded setUp.
        case = fixture.Federation()
        case.root, case.pins, case.target = self.root, self.pins, self.target
        try:
            case.approved()
        except ValueError as error:
            # Preserve the installed files and their permissions. Git checkouts
            # reproduce the same commits but do not retain private Unix modes.
            cfg = self.root / "enterprise/.docsconfig"
            if str(error) != f"非常规文件: {cfg}" or cfg.stat().st_mode & 0o777 != 0o600:
                raise
            print("未解除：安装配置 0600 阻止原地切换。以下仅验证同提交 Git 克隆。", file=sys.stderr)
            installed = self.root / "installed"
            installed.mkdir()
            for layer, pin in self.pins.items():
                repo = self.root / layer
                original = repo.rename(installed / layer)
                git(self.root, "clone", "--quiet", "--no-local", str(original), str(repo))
                check(git(repo, "rev-parse", "main") == pin, layer)
            case.approved()
        for row in case.plan["libraries"]:
            layer = row["layer"]
            preview = json.loads(self.command(
                self.upgrade, "preview", "--library", self.root / layer, "--source", self.source,
                "--version", "2026.1229.2", "--mode", "incremental", "--model-commit", self.target))
            check(preview["route"] == "federation" and not preview["changes"] and
                  preview["commit"] == self.release and preview["model"] == row["model"] and
                  row["pin"] == self.pins[layer], layer)

        before = case.contents()

        def interrupt(layer, phase):
            if (layer, phase) == ("business", "verified"):
                raise InterruptedError("模拟第二库切换后中断")

        with case.assertRaisesRegex(InterruptedError, "模拟第二库"):
            case.window.apply(case.plan, **case.authorization, progress=interrupt)
        case.window = fixture.entry.Window(self.root)
        case.blocked()
        check(case.changed() == ["enterprise", "business"], "中断位置")
        case.window.rollback(**case.authorization)
        with case.window.access():
            check(not case.changed() and before == case.contents(), "回退文件或基线不一致")
        # A restored worktree can invalidate the previous preview. Review again
        # and require identical input commits and approved output bytes.
        previous = case.plan
        case.approved()
        for old, new in zip(previous["libraries"], case.plan["libraries"], strict=True):
            check(all(old[k] == new[k] for k in ("pin", "layer", "commit", "model", "outputs")),
                  new["layer"])
        case.window.apply(case.plan, **case.authorization)
        with case.window.access():
            for layer, pin in self.pins.items():
                repo = self.root / layer
                cfg = config(repo)
                check(git(repo, "rev-parse", "main^") == pin and not git(repo, "status", "--porcelain")
                      and cfg["BASELINE_COMMIT"] == self.release and cfg["MODEL_COMMIT"] == self.target
                      and cfg["MODEL_SHA256"] == model.digest(json.loads(model.TOOL.read_bytes())), layer)
                compare_outputs(self.root / "output" / layer, repo / "derived")


def compare_outputs(expected, actual):
    def files(root):
        return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}

    def index(payload):
        data = json.loads(payload.pop(Path("index.json")))
        checksum = data.pop("checksum")
        check(chapters.digest(chapters.encode(data)) == checksum, "索引校验和错误")
        # Installed CLI sorts paths, Window traverses layers in governance order.
        data["upstream"].sort(key=lambda row: (row["library"], row["commit"]))
        return data

    left, right = files(expected), files(actual)
    check(index(left) == index(right) and left == right, actual)


if __name__ == "__main__":
    import unittest
    print("仅限隔离复验。保留现行基线，生产迁移、正式停写和恢复未核实。", file=sys.stderr)
    unittest.main(module="test_lightweight")
