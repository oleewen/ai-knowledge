"""任务 8：SDX 产物与共享契约。

隔离 design 后只读 architecture 契约。连字符 IDEA-ID 与动态标签仍按现有规则解析。
本测试不读取 skills/sdx-design/references/central-spec-source.md。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


AGENT = Path(__file__).resolve().parents[2]
SDX = AGENT / "modules" / "sdx"
STAGES = (
    "shared",
    "domains",
    "solution",
    "analysis",
    "feature",
    "prd",
    "architecture",
    "design",
    "testing",
    "decision",
)
IDENTITY = SDX / "shared" / "contracts" / "identity.md"
CENTRAL = SDX / "architecture" / "contracts" / "central-spec.md"
ADR = SDX / "decision" / "contracts" / "adr.md"
LIFECYCLE = SDX / "decision" / "contracts" / "lifecycle.md"
FUNCTION = SDX / "architecture" / "src" / "sdx-architect" / "validate-function.sh"
NAMING = AGENT / "modules" / "knowledge" / "instance" / "contracts" / "identity.md"


PRD_FIXTURE = """---
id: "PRD-ORDER-01-1"
title: "订单需求"
version: "1.0.0"
status: "draft"
created: "2026-10-22"
updated: "2026-10-22"
author: "产品"
reviewers: []
parent: "FEATURE-ORDER-01"
mvp_phase: "MVP-1"
---
# 订单需求
## 1. 产品概述
### 1.2 成功标准
## 2. 业务流程
### 2.1 核心业务流程
```mermaid
flowchart LR
    A --> B
```
## 3. 产品交互
## 4. 用例模型
### 4.1 用例图
UC-001
## 5. 用户故事
### 5.1 用户故事清单
US-001 关联 FR-001
## 6. 功能模块设计
## 7. 业务规则汇总
## 8. 数据字典
## 9. 非功能需求
## 10. 验收标准
### 10.1 功能验收标准
AC-001
## 11. 附录
### 11.3 质量自查表
"""


def bash5() -> str:
    candidates = [
        os.environ.get("BASH5"),
        shutil.which("bash"),
        "/opt/homebrew/bin/bash",
        "/usr/local/bin/bash",
    ]
    for candidate in candidates:
        if not candidate or not Path(candidate).is_file():
            continue
        result = subprocess.run(
            [candidate, "-c", "test ${BASH_VERSINFO[0]} -ge 5"],
            check=False,
            capture_output=True,
        )
        if result.returncode == 0:
            return candidate
    raise AssertionError("需要 Bash 5+，当前环境找不到")


def _entity(app: str, ms: str) -> tuple[str, str]:
    app_body = f"""---
ontology:
  version: 1
  id: "{app}"
  type: "Application"
  title: "Test Application"
  description: "Test entity"
  tags: [application, APP]
  timestamp: "2026-11-07T00:00:00+08:00"
  hierarchy: APP
---
<!-- markdownlint-disable-next-line MD025 -->
# Test Application

## 关系

- implements_to: SYS-CASE
- implemented_by: {app}/{ms}

## 跨视角

## 详细说明

Test.
"""
    ms_body = f"""---
ontology:
  version: 1
  id: "{app}/{ms}"
  type: "Microservice"
  title: "Test Microservice"
  description: "Test entity"
  tags: [application, MS]
  timestamp: "2026-11-07T00:00:00+08:00"
  hierarchy: MS
---
<!-- markdownlint-disable-next-line MD025 -->
# Test Microservice

## 关系

- implements_to: {app}

## 跨视角

## 详细说明

Test.
"""
    return app_body, ms_body


def _function(idea: str, phase: str, label: str) -> str:
    stem = f"FUNCTION-{idea}-{phase}-{label}"
    return f"""---
id: "{stem}"
title: "测试功能规约"
version: "1.0.0"
status: "draft"
created: "2026-12-11"
updated: "2026-12-11"
author: "architect"
reviewers: []
parent: "ASD-{idea}-{phase}"
refs: ["../PRD-{idea}-{phase}.md"]
scope:
  fr: ["FR-1"]
  uc: ["UC-1"]
  br: ["BR-1"]
  ex: ["EX-1"]
---
# 功能规约
"""


class Cutover08Tests(unittest.TestCase):
    def test_stage_directories_are_siblings(self):
        """十个阶段目录同级，analysis、feature、prd 不嵌进 solution。"""
        self.assertTrue(SDX.is_dir(), f"缺少模块目录: {SDX}")
        children = sorted(path.name for path in SDX.iterdir() if path.is_dir())
        self.assertEqual(children, sorted(STAGES))
        for nested in ("analysis", "feature", "prd"):
            self.assertFalse((SDX / "solution" / nested).exists())

    def test_identity_defines_idea_id_and_keeps_naming_entry(self):
        """shared/identity.md 定义 IDEA-ID，不收实体局部 ID；实体命名在 instance identity。"""
        self.assertTrue(IDENTITY.is_file(), f"缺少契约: {IDENTITY}")
        text = IDENTITY.read_text(encoding="utf-8")
        self.assertIn("IDEA-ID", text)
        self.assertIn("最右纯数字段", text)
        self.assertIn("可含连字符与数字", text)
        self.assertNotIn("实体 ID 格式", text)
        naming = NAMING.read_text(encoding="utf-8")
        self.assertIn("## 2. IDEA-ID", naming)
        self.assertIn("最右纯数字段", naming)

    def test_architecture_contract_is_readable_without_design_skill(self):
        """只打开 architecture 的 central-spec.md，仍能读到 FUNCTION 消费约束。"""
        self.assertTrue(CENTRAL.is_file(), f"缺少契约: {CENTRAL}")
        text = CENTRAL.read_text(encoding="utf-8")
        self.assertIn("FUNCTION 功能规约", text)
        self.assertIn("FUNCTION-*.md", text)
        self.assertIn("确认内容基线", text)
        self.assertIn("SHA-256", text)
        self.assertIn("Git HTTP 文件链接", text)
        self.assertIn("不复制规约、不修改中央仓", text)

    def test_decision_holds_adr_and_context_ledger(self):
        """ADR 与 CONTEXT 台账契约在 decision。"""
        self.assertTrue(ADR.is_file(), f"缺少契约: {ADR}")
        self.assertTrue(LIFECYCLE.is_file(), f"缺少契约: {LIFECYCLE}")
        adr = ADR.read_text(encoding="utf-8")
        lifecycle = LIFECYCLE.read_text(encoding="utf-8")
        self.assertIn("CONTEXT.md 台账", adr)
        self.assertIn("决策编号", adr)
        self.assertIn("ADR锚点", adr)
        self.assertIn("CONTEXT.md", lifecycle)
        self.assertIn("ADR-*.md", lifecycle)
        self.assertIn("## CONTEXT.md 台账", adr)

    def test_feature_and_prd_scripts_validate_without_modules(self):
        """只复制技能脚本、没有 modules 时，feature 与 prd 仍给出校验结果。"""
        bash = bash5()
        feature_doc = (
            AGENT / "skills" / "sdx-feature" / "tests" / "fixtures" / "FEATURE-261022-审批提效.md"
        ).read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory(prefix="cutover-08-nomodules-") as temporary:
            root = Path(temporary)
            feature_scripts = root / "sdx-feature" / "scripts"
            prd_scripts = root / "sdx-prd" / "scripts"
            feature_scripts.mkdir(parents=True)
            prd_scripts.mkdir(parents=True)
            for name, source, dest in (
                ("validate-feature.sh", AGENT / "skills" / "sdx-feature" / "scripts", feature_scripts),
                ("validate_feature.py", AGENT / "skills" / "sdx-feature" / "scripts", feature_scripts),
                ("validate-prd.sh", AGENT / "skills" / "sdx-prd" / "scripts", prd_scripts),
                ("validate_prd.py", AGENT / "skills" / "sdx-prd" / "scripts", prd_scripts),
            ):
                shutil.copy(source / name, dest / name)
            self.assertFalse((root / "modules").exists())
            self.assertFalse(any(path.name == "modules" and path.is_dir() for path in root.rglob("*")))
            feature_file = root / "FEATURE-261022-审批提效.md"
            prd_file = root / "PRD-ORDER-01-1.md"
            feature_file.write_text(feature_doc, encoding="utf-8", newline="\n")
            prd_file.write_text(PRD_FIXTURE, encoding="utf-8", newline="\n")
            feature = subprocess.run(
                [bash, str(feature_scripts / "validate-feature.sh"), "--file", str(feature_file)],
                check=False,
                capture_output=True,
                text=True,
            )
            prd = subprocess.run(
                [bash, str(prd_scripts / "validate-prd.sh"), "--file", str(prd_file)],
                check=False,
                capture_output=True,
                text=True,
            )
        feature_out = feature.stdout + feature.stderr
        prd_out = prd.stdout + prd.stderr
        self.assertNotIn("未找到模块实现", feature_out)
        self.assertNotIn("未找到模块实现", prd_out)
        self.assertEqual(feature.returncode, 0, feature_out)
        self.assertIn("校验通过", feature_out)
        self.assertEqual(prd.returncode, 0, prd_out)
        self.assertIn("status=PASS", prd_out)

    def test_hyphenated_idea_and_dynamic_labels_keep_current_rules(self):
        """CASE-2 与 sample-service-sample-order 可解析，未登记 foo-bar 仍拒绝。"""
        self.assertTrue(FUNCTION.is_file(), f"缺少模块校验器: {FUNCTION}")
        bash = bash5()
        with tempfile.TemporaryDirectory(prefix="cutover-08-") as temporary:
            root = Path(temporary)
            repo = root / "repo"
            docs = repo / "docs"
            (root / "agent").mkdir(parents=True)
            repo.mkdir(parents=True)
            (root / "agent" / "configs").write_text(
                f"WORK_SPACE={root}\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / ".docsconfig").write_text(
                "\n".join(
                    [
                        f"AGENT_ROOT={root}",
                        "AGENT_DIR=agent",
                        "REPO_DIR=repo",
                        "DOC_DIR=docs",
                        "KNOWLEDGE_TYPE=system",
                        "",
                    ]
                ),
                encoding="utf-8",
                newline="\n",
            )
            for app, ms in (
                ("APP-SAMPLE-APP", "MS-SAMPLE-MS"),
                ("APP-SAMPLE-SERVICE", "MS-SAMPLE-ORDER"),
            ):
                app_body, ms_body = _entity(app, ms)
                app_dir = docs / "knowledge" / "application" / "SYS-CASE" / app
                ms_dir = app_dir / ms
                ms_dir.mkdir(parents=True)
                (app_dir / f"{app}.md").write_text(app_body, encoding="utf-8", newline="\n")
                (ms_dir / f"{ms}.md").write_text(ms_body, encoding="utf-8", newline="\n")

            hyphen = self._place(
                docs,
                "CASE-2",
                "1",
                "sample-app-sample-ms",
            )
            dynamic = self._place(
                docs,
                "CASE",
                "1",
                "sample-service-sample-order",
            )
            rejected = self._place(docs, "CASE", "1", "foo-bar")

            hyphen_code, hyphen_out = self._run(bash, repo, hyphen)
            dynamic_code, dynamic_out = self._run(bash, repo, dynamic)
            rejected_code, rejected_out = self._run(bash, repo, rejected)

        self.assertEqual(hyphen_code, 0, hyphen_out)
        self.assertIn("错误: 0", hyphen_out)
        self.assertNotIn("与文件名不一致", hyphen_out)
        self.assertEqual(dynamic_code, 0, dynamic_out)
        self.assertIn("错误: 0", dynamic_out)
        self.assertNotIn("归属标签", dynamic_out)
        self.assertEqual(rejected_code, 1, rejected_out)
        self.assertIn("foo-bar", rejected_out)
        self.assertIn("归属标签", rejected_out)
        self.assertNotIn("错误: 0", rejected_out)

    def _place(self, docs: Path, idea: str, phase: str, label: str) -> Path:
        path = (
            docs
            / "requirements"
            / f"REQUIREMENT-{idea}"
            / f"MVP-{phase}"
            / "specs"
            / f"FUNCTION-{idea}-{phase}-{label}.md"
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_function(idea, phase, label), encoding="utf-8", newline="\n")
        return path

    def _run(self, bash: str, repo: Path, target: Path) -> tuple[int, str]:
        result = subprocess.run(
            [bash, str(FUNCTION), "--file", str(target)],
            cwd=repo,
            check=False,
            capture_output=True,
            text=True,
        )
        return result.returncode, result.stdout + result.stderr


if __name__ == "__main__":
    unittest.main()
