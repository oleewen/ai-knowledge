"""Check external sources against the pinned upstream without network access."""
import hashlib
import json
import os
from pathlib import Path
import re
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
LOCK = json.loads((ROOT / "tests/upstream/sources.lock.json").read_text())
NAMES = {"grilling", "to-spec", "to-tickets", "implement-spec", "implement", "tdd", "code-review"}


class NativeStages(unittest.TestCase):
    def test_source_record_and_license(self):
        upstream = ROOT / "tests/upstream"
        self.assertEqual(set(LOCK["skills"]), NAMES)
        self.assertEqual(hashlib.sha256((upstream / "sources.lock.json").read_bytes()).hexdigest(),
                         "9418ae550e70e0739f6cce1eb829239a663a1aaf6c17bf8555de2cbc30beb505")
        for path in (upstream / "LICENSE", ROOT / "LICENSE"):
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), LOCK["license_sha256"])

    @unittest.skipUnless(os.environ.get("SDD_UPSTREAM_ROOT"), "set SDD_UPSTREAM_ROOT to the pinned checkout")
    def test_pinned_execution_files(self):
        source = Path(os.environ["SDD_UPSTREAM_ROOT"])
        license_file = source / LOCK["license_path"]
        self.assertEqual(hashlib.sha256(license_file.read_bytes()).hexdigest(), LOCK["license_sha256"])
        for name, entry in LOCK["skills"].items():
            for path, hashes in entry["sha256"].items():
                with self.subTest(name=name, path=path):
                    body = (source / entry["path"] / path).read_bytes()
                    self.assertEqual(hashlib.sha256(body).hexdigest(), hashes["upstream"])

    def test_native_invocation_and_routing(self):
        cases = json.loads((ROOT / "evals/routing.json").read_text())["samples"]
        for name in NAMES:
            mention = "@grilling" if name == "grilling" else "$" + name
            self.assertTrue(any(row["kind"] == "adjacent" and row["expect"] == "no-match"
                                and mention in row["prompt"].split() for row in cases), name)
        self.assertTrue(any("@sdd @grilling" in row["prompt"] and row["expect"] == "sdd"
                            for row in cases))

    def test_context_handoffs_cover_installed_presets(self):
        cases = json.loads((ROOT / "evals/routing.json").read_text())["handoffs"]
        presets = NAMES | {"change-impact-analysis", "finish", "retro"}
        self.assertEqual({case["stage"] for case in cases}, presets)
        for case in cases:
            with self.subTest(case=case):
                words = case["prompt"].split()
                self.assertIn(words[0], {"@sdd", "/sdd", "$sdd"})
                self.assertFalse({word[1:] for word in words[1:] if word.startswith(("@", "/", "$"))} & presets)
                self.assertTrue(case["context"].strip())

    def test_grilling_provider_order_and_handoff(self):
        refs = ROOT / "references"
        preset = (refs / "capabilities/clarification.md").read_text()
        self.assertNotIn("invocation.md", preset)
        self.assertIn("当前适配页", preset)
        policy = (refs / "frameworks/tospec.md").read_text().split("## 追问入口", 1)[1].split("\n## ", 1)[0]
        self.assertLess(policy.index("仓内新版"), policy.index("mattpocock/skills"))
        self.assertIn("一次一问", policy)
        self.assertIn("暂停追问", policy)
        self.assertIn("已确认项不重问", preset)
        for group, number in (("workflow", "001"), ("requirements", "002")):
            samples = json.loads((ROOT / f"evals/{group}.json").read_text())["evals"]
            case = next(c for c in samples if c["id"] == "grilling-trigger-" + number)
            self.assertIn("@sdd @grilling", case["prompt"])

    def test_call_protocol_cannot_grant_framework_privileges(self):
        refs = ROOT / "references"
        protocol = (refs / "invocation.md").read_text()
        self.assertNotRegex(protocol, r"(?i)tospec|speckit|openspec|implement|to-spec|to-tickets|grilling|本地提交|串行合入")
        for rule in ("disable-model-invocation: true", "显式", "禁止", "方法复用", "来源", "撤权", "受限调用"):
            self.assertIn(rule, protocol)
        for name in ("implementation", "tickets", "specification", "impact-analysis", "design"):
            method = (refs / f"capabilities/{name}.md").read_text()
            self.assertNotRegex(method, r"(?i)tospec|invocation.md|直接验证并提交|可直接用本次预览摘要发布")

    def test_read_batches_and_resume_boundaries(self):
        refs = ROOT / "references"
        workflow = (refs / "workflow.md").read_text()
        for scenario, expected in (
            ("仅澄清", ["stages/requirements.md", "capabilities/clarification.md"]),
            ("澄清后生成规格", ["stages/requirements.md", "capabilities/clarification.md",
                               "capabilities/specification.md"]),
            ("设计后接续拆票", ["stages/development.md", "capabilities/tickets.md#拆票方法"]),
        ):
            with self.subTest(scenario=scenario):
                rows = [line for line in workflow.splitlines() if line.startswith("| " + scenario + " |")]
                self.assertEqual(len(rows), 1)
                self.assertEqual(re.findall(r"\]\(([^)]+)\)", rows[0]), expected)
        for rule in ("当前适配页", "外部调用前", "撤权", "摘要", "Git", "外改", "区间", "批次", "未知"):
            self.assertIn(rule, workflow)
        self.assertIn("仅要求澄清时交接即停", (refs / "stages/requirements.md").read_text())
        self.assertIn("仅预览时交回即停", (refs / "stages/development.md").read_text())

    def test_design_resume_defers_publish_example(self):
        refs = ROOT / "references"
        workflow = (refs / "workflow.md").read_text()
        row = next(line for line in workflow.splitlines() if line.startswith("| 设计后接续拆票 |"))
        batch = []
        for link in re.findall(r"\]\(([^)]+)\)", row):
            path, _, section = link.partition("#")
            body = (refs / path).read_text()
            if section:
                body = body.split("\n## " + section + "\n", 1)[1].split("\n## ", 1)[0]
            batch.append(body)
        loaded = "\n".join(batch)
        self.assertNotIn("```json", loaded)
        self.assertNotIn("稳定单元编号", loaded)
        for rule in ("纵向", "多对多", "一名责任人", "同票接续", "隔离工作树",
                     "无法开工", "独立性", "blocked_by"):
            self.assertIn(rule, loaded)
        self.assertIn("../contracts/ticket.md#预览与发布", loaded)
        self.assertIn("仅发布前读取", loaded)
        self.assertIn("](#有设计的批次示例)", loaded)
        example = (refs / "capabilities/tickets.md").read_text().split("\n## 有设计的批次示例\n", 1)[1]
        payload = json.loads(example.split("```json", 1)[1].split("```", 1)[0])
        self.assertIn(payload["tickets"][0]["snapshot"]["unit"], payload["confirmed"])

    def test_local_implementation_authority(self):
        refs = ROOT / "references"
        gates = (refs / "frameworks/tospec.md").read_text()
        for path in ("gates.md", "commands.md", "contracts/evidence.md", "frameworks.md"):
            common = (refs / path).read_text()
            self.assertNotRegex(common, r"(?i)tospec|spec kit|openspec|custom|直接任务、独立单票和受委派任务")
        worker = (refs / "capabilities/implementation.md").read_text()
        coordinator = (refs / "capabilities/orchestration.md").read_text()
        self.assertIn("仅批准发布工单时，发布后即停", gates)
        self.assertIn("明确要求实施", gates)
        self.assertIn("直接任务、独立单票和受委派任务", gates)
        self.assertIn("本地提交", gates)
        self.assertIn("隔离工作树", gates)
        self.assertIn("范围限于本次改动", gates)
        self.assertIn("受委派者只读权威票", worker)
        self.assertIn("可并行实施", gates)
        self.assertIn("每票串行合入并通过组合复验", coordinator)
        self.assertIn("失败保留现场", coordinator)
        self.assertIn("仍需另行授权", gates)
        for action in ("重置", "合入主干", "推送", "开 PR", "清理"):
            self.assertIn(action, gates.split("仍需另行授权", 1)[1])

    def test_finish_handoff_and_authority(self):
        refs = ROOT / "references"
        workflow = (refs / "workflow.md").read_text()
        self.assertIn("](stages/delivery.md)", workflow)
        development = (refs / "stages/development.md").read_text()
        self.assertIn("](../capabilities/impact-analysis.md)", development)
        self.assertIn("受委派者交接即停", development)
        self.assertIn("不自动调用", workflow)
        preset = (refs / "stages/delivery.md").read_text()
        self.assertIn("](../contracts/finish.md)", preset)
        self.assertIn("result=completed", preset)
        policy = (refs / "contracts/finish.md").read_text()
        for rule in ("统一确认一次", "禁止合入 `main`", "原始基线分支", "受委派者",
                     "无待处理资源", "禁止强制", "不推送", "git merge-base --is-ancestor",
                     "git update-ref --no-deref --stdin", "获批旧提交", "prepare 持锁",
                     "逐个锁定已登记工作树的 HEAD", "直到删除事务结束", "未检出才提交事务",
                     "写句柄", "人工接续"):
            self.assertIn(rule, policy)
        steps = ["1. **合并**", "2. **整批预检**", "3. **归档**", "4. **清理**"]
        merge, preview, archive, clean = [policy.index(step) for step in steps]
        for rule in ("释放前", "暂停全部收尾", "未明确批准则不执行",
                     "拒绝时保留现场，不合并、不归档、不清理", "保留工作区", "保留项"):
            self.assertIn(rule, policy[:merge])
        for rule in ("最终版本复验", "审查", "唯一证据"):
            self.assertIn(rule, policy[merge:preview])
        for rule in ("--dry-run", "preflight_checklist", "整批均不移动、不清理"):
            self.assertIn(rule, policy[preview:archive])
        self.assertIn("--apply", policy[archive:clean])
        self.assertIn("全批核验", policy[archive:clean])
        self.assertIn("实施分支", policy[clean:])
        self.assertIn(".sdd-writer", policy)
        acceptance = (refs / "contracts/acceptance.md").read_text()
        self.assertNotIn("scripts/sdd.py archive", acceptance)
        self.assertIn("finish.md#归档", acceptance.split("## 归档\n")[1])
        self.assertIn("仅验收", acceptance)
        self.assertIn("scripts/sdd.py archive", policy.split("## 归档\n")[1])
        cleanup = policy.split("## 临时证据清理\n")[1].split("\n## ", 1)[0]
        self.assertIn("适配页明确授权", cleanup)
        self.assertIn("evidence.md#临时证据清理", cleanup)
        evidence = (refs / "contracts/evidence.md").read_text()
        self.assertIn("finish.md#临时证据清理", evidence)
        self.assertIn("evidence-cleanup", evidence.split("## 临时证据清理\n")[1])

    def test_grilling_respects_endpoint(self):
        preset = (ROOT / "references/capabilities/clarification.md").read_text()
        self.assertIn("不生成规格或启动实施", preset)
        self.assertIn("确认共识不授予写权", preset)

    def test_coordinator_links_resolve_in_runtime(self):
        manifest = yaml.safe_load((ROOT / "manifest.yaml").read_text())
        included = [ROOT / path for path in manifest["distribution"]["include"]]
        docs = [ROOT / "SKILL.md"]
        for folder in ("references", "assets"):
            docs.extend((ROOT / folder).rglob("*.md"))
        for doc in docs:
            for href in re.findall(r"\]\(([^)]+)\)", doc.read_text()):
                if href.startswith("https://"):
                    continue
                path, _, anchor = href.partition("#")
                target = (doc.parent / path).resolve() if path else doc.resolve()
                self.assertTrue(target.is_file(), (doc.name, href))
                self.assertTrue(any(target.is_relative_to(p) for p in included), href)
                if anchor:
                    headings = re.findall(r"^#+ +(.+)$", target.read_text(), re.M)
                    self.assertIn(anchor, {h.lower().lstrip("@").replace(" ", "-") for h in headings}, href)
        self.assertIn("shared_scheduling_contract", manifest["risk_capabilities"])
        for case in ("R04", "R10", "R11", "R14", "R15"):
            self.assertIn(case, (ROOT / "tests/ACCEPTANCE.md").read_text())

    def test_entry_and_reference_layout(self):
        entry = (ROOT / "SKILL.md").read_text()
        self.assertLessEqual(len(entry.splitlines()), 55)
        for section in ("边界", "最短路径", "最少输入 / 风险约束", "产出", "评测 / 脚本"):
            self.assertIn("## " + section, entry)
        refs = ROOT / "references"
        index = (refs / "README.md").read_text()
        for doc in ("gates.md", "workflow.md", "gotchas.md", "README.md"):
            self.assertIn(f"](references/{doc})", entry)
            self.assertTrue((refs / doc).is_file())
        for path in refs.rglob("*.md"):
            if path.name != "README.md":
                self.assertIn(f"]({path.relative_to(refs)})", index)
        self.assertNotIn("references/tospec/", entry)

    def test_mode_names_match_delivery_paths(self):
        entry = (ROOT / "references/stages/development.md").read_text()
        for mode, tokens in (("快速实现", ("局部修改", "不额外建票")),
                             ("简单串行", ("独立单票", "逐票认领")),
                             ("复杂并行", ("隔离工作树", "串行合入"))):
            rows = [line for line in entry.splitlines() if line.startswith(f"- {mode}模式")]
            self.assertEqual(len(rows), 1, mode)
            for token in tokens:
                self.assertIn(token, rows[0])
        cases = json.loads((ROOT / "evals/routing.json").read_text())["samples"]
        for phrase in ("快速实现模式直接", "简单串行模式按一张工单"):
            self.assertTrue(any(phrase in c["prompt"] and c["expect"] == "sdd" for c in cases))

    def test_stage_presets(self):
        entry = (ROOT / "SKILL.md").read_text()
        index = (ROOT / "references/README.md").read_text()
        troubleshooting = (ROOT / "references/gotchas.md").read_text()
        self.assertFalse((ROOT / "references/tospec").exists())
        for name, capability in (("grilling", "clarification"), ("to-spec", "specification"),
                                 ("to-tickets", "tickets"), ("implement-spec", "orchestration"),
                                 ("implement", "implementation"), ("tdd", "testing"),
                                 ("code-review", "review")):
            rel = f"capabilities/{capability}.md"
            self.assertIn(f"]({rel})", index)
            heading = "@grilling" if name == "grilling" else name
            self.assertIn(f"## {heading}\n", troubleshooting)
            self.assertTrue((ROOT / "references" / rel).read_text().strip(), rel)
            self.assertFalse((ROOT / "references" / name).exists(), name)
        self.assertIn("@sdd @grilling", entry)
        body = entry.split("---", 2)[2]
        self.assertNotRegex(body, r"ToSpec|Spec Kit|OpenSpec|识别目标 →")
        self.assertNotRegex(index, r"(?m)^\d+\. \[")
        workflow = (ROOT / "references/workflow.md").read_text()
        for stage in ("requirements", "development", "delivery"):
            self.assertIn(f"](stages/{stage}.md)", workflow)
        for heading in ("1-识别目标", "2-选用框架", "3-需求澄清", "4-设计实现", "完整交付", "6-复盘改进"):
            self.assertIn("## " + heading, workflow.splitlines())
        self.assertNotIn("交接即停", workflow)
        design = (ROOT / "references/capabilities/design.md").read_text()
        self.assertNotRegex(design, r"ticket(s)?[.]md|commands[.]md|```json")

    def test_native_orchestration_and_coordinator_authority(self):
        refs = ROOT / "references"
        preset = (refs / "capabilities/orchestration.md").read_text()
        for duty in ("不再委派", "串行合入", "补派", "组合复验"):
            self.assertIn(duty, preset)
        self.assertIn("../contracts/scheduling.md#批次建议", preset)
        normal = (refs / "contracts/execution.md").read_text()
        recovery = (refs / "contracts/execution-recovery.md").read_text()
        for heading, command in (("跨会话恢复", "recover FEATURE ISSUE"),
                                 ("历史核查", "历史摘要只能")):
            self.assertIn(f"execution-recovery.md#{heading}", normal)
            self.assertIn(command, recovery.split(f"## {heading}\n", 1)[1])
            self.assertNotIn(command, normal)
        self.assertIn("baseline FEATURE ISSUE", normal.split("## 建立基线\n", 1)[1])
        self.assertIn("基线证据", normal.split("## 释放与历史核查\n", 1)[1])
        scheduling = (refs / "contracts/scheduling.md").read_text()
        self.assertIn("剩余最长依赖链", scheduling)
        self.assertIn("git.md#工作树与试合并", scheduling)
        framework = (refs / "frameworks/tospec.md").read_text()
        self.assertIn("交用户决定是否由 sdd 接管", framework)
        self.assertIn("主 Agent 保留认领、派工、集成和写票权", framework)

    def test_examples_use_public_scripts(self):
        refs = ROOT / "references"
        for script, page in (("publish", "commands.md"), ("dispatch", "contracts/scheduling.md")):
            commands = (refs / page).read_text()
            self.assertIn(f"scripts/sdd.py {script}", commands)
            self.assertNotIn(f"scripts/{script}.py", commands)
        for preset in (refs / "capabilities").glob("*.md"):
            self.assertNotIn("scripts/", preset.read_text(), preset)

    def test_framework_replays(self):
        from scripts.lib.config import select_framework

        refs = ROOT / "references"
        cases = json.loads((ROOT / "evals/frameworks.json").read_text())["evals"]
        self.assertEqual({case["framework"] for case in cases}, {"tospec", "openspec", "speckit"})
        for case in cases:
            with self.subTest(case=case):
                name = select_framework(ROOT, requested=case["framework"])
                doc = (refs / "frameworks" / f"{name}.md").read_text()
                for term in (case["method"], "spec.md", "design.md", "暂停", "调用"):
                    self.assertIn(term, doc)
                self.assertTrue(case["missing"])

    def test_delivery_modes_and_delegate_limits(self):
        refs = ROOT / "references"
        stage = (refs / "stages/development.md").read_text()
        for mode, rule in (("快速实现模式", "升级"), ("简单串行模式", "同一工作区"),
                           ("复杂并行模式", "隔离工作树")):
            self.assertRegex(stage, rf"{mode}[^\n]*{rule}")
        for name in ("capabilities/implementation.md", "contracts/git.md"):
            self.assertIn(f"](../{name})", stage)
            self.assertTrue((refs / name).is_file())
        limits = (refs / "delegation.md").read_text()
        for rule in ("不再委派", "不传递凭据", "工单写权", "方法复用", "完整调用"):
            self.assertIn(rule, limits)
