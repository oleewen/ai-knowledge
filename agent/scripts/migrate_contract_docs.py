#!/usr/bin/env python3
"""One-shot contract docs migration: agent/knowledge + agent/references → semantics/layouts/protocols."""
from __future__ import annotations

import re
import shutil
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
AGENT = REPO / "agent"
KNOW = AGENT / "knowledge"
REF = AGENT / "references"

SEM = AGENT / "semantics"
LAY = AGENT / "layouts"
PRO = AGENT / "protocols"

PERSPECTIVES = [
    ("business", "业务视角"),
    ("product", "产品视角"),
    ("application", "应用视角"),
    ("data", "数据视角"),
    ("technical", "技术视角"),
]

# Longest-first path replacements (old suffix → new relative to agent/)
PATH_MAP: list[tuple[str, str]] = [
    ("agent/knowledge/knowledge-governance.md", "agent/semantics/governance/governance.md"),
    ("agent/knowledge/knowledge-validation.md", "agent/semantics/quality/validation.md"),
    ("agent/knowledge/knowledge-profile-v2.md", "agent/semantics/quality/profile.md"),
    ("agent/knowledge/knowledge-reference-rules.md", "agent/semantics/linking/federation.md"),
    ("agent/knowledge/knowledge-evidence.md", "agent/semantics/schema/okf.md#来源核对"),
    ("agent/knowledge/naming-conventions.md", "agent/semantics/governance/naming.md"),
    ("agent/knowledge/entity-relations.md", "agent/semantics/schema/relations.md"),
    ("agent/knowledge/overview-spec.md", "agent/semantics/schema/overview.md"),
    ("agent/knowledge/federation-config.md", "agent/semantics/linking/federation.md"),
    ("agent/knowledge/architecture-principles.md", "agent/semantics/governance/principles.md"),
    ("agent/knowledge/adr-guidelines.md", "agent/semantics/adr/adr.md"),
    ("agent/knowledge/adr-template.md", "agent/semantics/adr/adr.md#模板附录"),
    ("agent/knowledge/okf-spec.md", "agent/semantics/schema/okf.md"),
    ("agent/knowledge/glossary.md", "agent/semantics/governance/glossary.md"),
    ("agent/knowledge/business-meta.md", "agent/semantics/schema/perspective-meta.md#业务视角"),
    ("agent/knowledge/product-meta.md", "agent/semantics/schema/perspective-meta.md#产品视角"),
    ("agent/knowledge/application-meta.md", "agent/semantics/schema/perspective-meta.md#应用视角"),
    ("agent/knowledge/data-meta.md", "agent/semantics/schema/perspective-meta.md#数据视角"),
    ("agent/knowledge/technical-meta.md", "agent/semantics/schema/perspective-meta.md#技术视角"),
    ("agent/knowledge/adr/ADR-001-remove-source-identity-and-evidence-section.md", "agent/semantics/schema/okf.md#来源核对"),
    ("agent/knowledge/adr/ADR-001-implementation-plan.md", "agent/semantics/schema/okf.md#来源核对"),
    ("agent/knowledge/README.md", "agent/semantics/README.md"),
    ("agent/references/knowledge-layout.md", "agent/layouts/knowledge/tree.md"),
    ("agent/references/skill-layout.md", "agent/layouts/skills/tree.md"),
    ("agent/references/skill-skeleton.md", "agent/layouts/skills/skill-md.md"),
    ("agent/references/workflow-routing.md", "agent/protocols/routing/skills.md"),
    ("agent/references/intent-clarify.md", "agent/protocols/cycle/clarify.md"),
    ("agent/references/unit-cycle-protocol.md", "agent/protocols/cycle/unit-cycle.md"),
    ("agent/references/grilling-skill.md", "agent/protocols/cycle/grilling.md"),
    ("agent/references/light-flow-actions.md", "agent/protocols/cycle/light-flow.md"),
    ("agent/references/todo-protocol.md", "agent/protocols/cycle/todo.md"),
    ("agent/references/audience-and-language.md", "agent/protocols/quality/audience.md"),
    ("agent/references/simplify-principles.md", "agent/protocols/quality/simplify.md"),
    ("agent/references/sdx-adr-protocol.md", "agent/protocols/sdx/adr.md"),
    ("agent/references/session-spec-path.md", "agent/layouts/documents/session-path.md"),
    ("agent/references/README.md", "agent/protocols/README.md"),
    ("agent/rules/document/document-guidelines.md", "agent/layouts/documents/markdown.md"),
    ("agent/rules/coding/git-guidelines.md", "agent/protocols/engineering/git.md"),
    ("agent/skills/docs-okf/references/path-resolution.md", "agent/layouts/knowledge/okf-paths.md"),
    ("agent/skills/docs-agent/references/three-file-spec.md", "agent/layouts/documents/entry-files.md"),
    ("agent/skills/docs-build/references/builtin-config.md", "agent/semantics/README.md"),
]

# Relative variants inside agent/
REL_PATH_MAP: list[tuple[str, str]] = []
for old, new in PATH_MAP:
    if old.startswith("agent/"):
        ro = old[len("agent/") :]
        rn = new[len("agent/") :]
        REL_PATH_MAP.append((ro, rn))
        REL_PATH_MAP.append((f"../knowledge/{Path(ro).name}", f"../semantics/{Path(rn).parent.relative_to('semantics')}/{Path(rn).name}" if "semantics" in rn else rn))
REL_PATH_MAP.sort(key=lambda x: -len(x[0]))

# .agents/ install mirror
DOT_AGENTS_MAP = [(o.replace("agent/", ".agents/"), n.replace("agent/", ".agents/")) for o, n in PATH_MAP]
DOT_AGENTS_MAP.sort(key=lambda x: -len(x[0]))

TEXT_SUFFIXES = {".md", ".py", ".sh", ".yml", ".yaml", ".json", ".txt", ".mdc", ".html", ".js", ".mjs"}


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def write(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def strip_frontmatter(text: str) -> str:
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end != -1:
            return text[end + 5 :].lstrip("\n")
    return text


def transform_arch_principles_split() -> None:
    src = read(KNOW / "architecture-principles.md")
    fm_end = src.find("\n---\n", 4) if src.startswith("---") else -1
    frontmatter = src[: fm_end + 5] if fm_end != -1 else ""
    body = src[fm_end + 5 :] if fm_end != -1 else src

    kp_block = """## 知识库原则

| ID | 名称 | 分类 | 陈述 |
| --- | --- | --- | --- |
| KP-01 | 单一事实源 | knowledge-management | 知识实体单点定义；引用遵守 [引用规范](../linking/federation.md)，关系按 [实体关系模型](../schema/relations.md)双向同步（含其明确例外）。 |
"""
    write(SEM / "governance/principles.md", f"""---
id: knowledge-principles
title: 知识库原则
version: "2.1"
tags: ["knowledge", "principles", "governance"]
---

# 知识库原则

与 [agent/rules](../../rules/CONVENTIONS.md) 治理配套；细则以 ADR / 评审为准。

## 元原则（知识库语境）

知识库治理沿用组织级元原则 MP-01/MP-02 的精神：原则可执行、可验证。组织级 MP/AP 见 [company/architecture-principles.md](../../../company/architecture-principles.md)。

{kp_block.strip()}
""")

    mp_ap = re.search(r"## 元原则\n\n.*?\n\n## 架构原则\n\n.*?\n\n## 知识库原则", body, re.S)
    if not mp_ap:
        raise RuntimeError("architecture-principles split failed")
    company_body = body[: body.find("## 知识库原则")].strip()
    company_body = company_body.replace(
        "[agent/rules](../rules/CONVENTIONS.md)",
        "[agent/rules](../agent/rules/CONVENTIONS.md)",
    )
    company_body = company_body.replace("knowledge-reference-rules.md", "semantics/linking/federation.md")
    company_body = company_body.replace("entity-relations.md", "semantics/schema/relations.md")
    write(
        REPO / "company/architecture-principles.md",
        frontmatter + "\n" + company_body + "\n",
    )


def build_perspective_meta() -> None:
    intro = """# 五视角实体元数据

> **定位**：五视角实体的字段必填性、属性与例外。公共术语见 [glossary](../governance/glossary.md)；关系见 [relations](../schema/relations.md)；命名见 [naming](../governance/naming.md)；落点见 [知识布局](../../layouts/knowledge/tree.md)；格式见 [OKF](../schema/okf.md)；治理见 [governance](../governance/governance.md)。

"""
    parts = [intro]
    for key, zh in PERSPECTIVES:
        raw = read(KNOW / f"{key}-meta.md")
        body = strip_frontmatter(raw)
        # drop duplicate H1
        body = re.sub(r"^# .+\n\n?", "", body, count=1)
        parts.append(f"## {zh} {{#{zh}}}\n\n{body.strip()}\n\n")
    write(SEM / "schema/perspective-meta.md", "\n".join(parts))


def transform_okf() -> None:
    text = read(KNOW / "okf-spec.md")
    ev = read(KNOW / "knowledge-evidence.md")
    ev_body = strip_frontmatter(ev) if ev.startswith("---") else ev
    ev_body = re.sub(r"^# .+\n\n?", "", ev_body, count=1)
    ev_body = ev_body.replace("[okf-spec](okf-spec.md)", "[okf-spec](okf.md)")
    ev_body = re.sub(r"\[ADR-001\]\([^)]+\)", "[来源核对](#来源核对)", ev_body)
    ev_body = ev_body.replace("adr/ADR-001-remove-source-identity-and-evidence-section.md", "okf.md#来源核对")
    appendix = "\n\n## 来源核对 {#来源核对}\n\n" + ev_body.strip() + "\n"
    text = re.sub(
        r"\[knowledge-evidence\.md\]\([^)]+\)",
        "[来源核对](#来源核对)",
        text,
    )
    text = re.sub(
        r"\[ADR-001\]\(adr/[^)]+\)",
        "[来源核对](#来源核对)",
        text,
    )
    text = re.sub(
        r"\(adr/ADR-001-[^)]+\)",
        "(#来源核对)",
        text,
    )
    # meta table pointers
    for key, zh in PERSPECTIVES:
        text = text.replace(f"[{key}-meta.md]({key}-meta.md)", f"[{zh}](perspective-meta.md#{zh})")
    write(SEM / "schema/okf.md", text.rstrip() + appendix)


def transform_validation() -> None:
    text = read(KNOW / "knowledge-validation.md")
    text = re.sub(
        r"## 工具现状与补核\n\n.*?(?=\n## 升级门禁)",
        "\n",
        text,
        flags=re.S,
    )
    text = text.replace(
        "汇总状态与 CLI 退出码见下文工具现状。",
        "汇总状态与 CLI 退出码见统一校验入口实现。",
    )
    text = re.sub(
        r"\[ADR-001\]\(adr/[^)]+\)",
        "[来源核对](../schema/okf.md#来源核对)",
        text,
    )
    text = text.replace("[knowledge-evidence.md](knowledge-evidence.md)", "[来源核对](../schema/okf.md#来源核对)")
    write(SEM / "quality/validation.md", text)


def transform_profile() -> None:
    text = read(KNOW / "knowledge-profile-v2.md")
    text = re.sub(
        r"\[knowledge-evidence\.md\]\([^)]+\)",
        "[来源核对](../schema/okf.md#来源核对)",
        text,
    )
    text = re.sub(r"\[ADR-001\]\(adr/[^)]+\)", "[来源核对](../schema/okf.md#来源核对)", text)
    # delete trailing tool-status paragraph
    text = re.sub(
        r"\n代码已接入只读统一分项校验.*TODO-LIST\.md\)\。.*\n",
        "\n",
        text,
        flags=re.S,
    )
    write(SEM / "quality/profile.md", text.rstrip() + "\n")


def transform_federation() -> None:
    rules = read(KNOW / "knowledge-reference-rules.md")
    fed = read(KNOW / "federation-config.md")
    fed_body = strip_frontmatter(fed) if fed.startswith("---") else fed
    fed_body = re.sub(r"^# .+\n\n?", "", fed_body, count=1)
    rules = re.sub(r"\[ADR-001\]\(adr/[^)]+\)", "[来源核对](../schema/okf.md#来源核对)", rules)
    rules = rules.replace("[knowledge-evidence.md](knowledge-evidence.md)", "[来源核对](../schema/okf.md#来源核对)")
    out = rules.rstrip() + "\n\n## 联邦清单与消费定位\n\n" + fed_body.strip() + "\n"
    write(SEM / "linking/federation.md", out)


def transform_adr() -> None:
    guide = read(KNOW / "adr-guidelines.md")
    tmpl = read(KNOW / "adr-template.md")
    tmpl_body = re.sub(r"^# .+\n\n?", "", tmpl, count=1)
    guide = guide.replace("[ADR 模板](adr-template.md)", "[模板附录](#模板附录)")
    guide = guide.replace("adr-template.md", "adr.md#模板附录")
    out = guide.rstrip() + "\n\n## 模板附录 {#模板附录}\n\n" + tmpl_body.strip() + "\n"
    write(SEM / "adr/adr.md", out)


def extract_gates_from_conventions() -> str:
    conv = read(AGENT / "rules/CONVENTIONS.md")
    m = re.search(r"## 三、文档产出协议.*?\n\n(.*?)\n\n---\n\n## 四、参考文档", conv, re.S)
    if not m:
        raise RuntimeError("CONVENTIONS §3 extract failed")
    body = m.group(1).strip()
  # fix links in extracted section
    return "# 文档产出闸门\n\n" + body + "\n"


def simple_copies() -> None:
    pairs = [
        (KNOW / "knowledge-governance.md", SEM / "governance/governance.md"),
        (KNOW / "glossary.md", SEM / "governance/glossary.md"),
        (KNOW / "naming-conventions.md", SEM / "governance/naming.md"),
        (KNOW / "entity-relations.md", SEM / "schema/relations.md"),
        (KNOW / "overview-spec.md", SEM / "schema/overview.md"),
        (REF / "knowledge-layout.md", LAY / "knowledge/tree.md"),
        (REF / "skill-layout.md", LAY / "skills/tree.md"),
        (REF / "skill-skeleton.md", LAY / "skills/skill-md.md"),
        (AGENT / "rules/document/document-guidelines.md", LAY / "documents/markdown.md"),
        (AGENT / "skills/docs-agent/references/three-file-spec.md", LAY / "documents/entry-files.md"),
        (REF / "session-spec-path.md", LAY / "documents/session-path.md"),
        (REF / "workflow-routing.md", PRO / "routing/skills.md"),
        (REF / "intent-clarify.md", PRO / "cycle/clarify.md"),
        (REF / "unit-cycle-protocol.md", PRO / "cycle/unit-cycle.md"),
        (REF / "grilling-skill.md", PRO / "cycle/grilling.md"),
        (REF / "light-flow-actions.md", PRO / "cycle/light-flow.md"),
        (REF / "todo-protocol.md", PRO / "cycle/todo.md"),
        (REF / "audience-and-language.md", PRO / "quality/audience.md"),
        (REF / "simplify-principles.md", PRO / "quality/simplify.md"),
        (REF / "sdx-adr-protocol.md", PRO / "sdx/adr.md"),
        (AGENT / "rules/coding/git-guidelines.md", PRO / "engineering/git.md"),
        (AGENT / "skills/docs-okf/references/path-resolution.md", LAY / "knowledge/okf-paths.md"),
    ]
    for src, dst in pairs:
        shutil.copy2(src, dst)


def fix_okf_paths_doc() -> None:
    p = LAY / "knowledge/okf-paths.md"
    text = read(p)
    text = text.replace("../../scripts/", "../../skills/docs-okf/scripts/")
    text = text.replace("../scripts/", "../../skills/docs-okf/scripts/")
    write(p, text)


def write_readmes() -> None:
    builtin = read(AGENT / "skills/docs-build/references/builtin-config.md")
    write(
        SEM / "README.md",
        """# 语义契约（semantics）

> 知识库实体、关系、校验与 ADR 的**语义真源**；物理落点见 [layouts/knowledge/tree.md](../layouts/knowledge/tree.md)，产出流程见 [protocols/](../protocols/README.md)。

## 组件

| 路径 | 职责 |
| --- | --- |
| [governance/governance.md](governance/governance.md) | 层职责、联邦、冲突与身份迁移 |
| [governance/glossary.md](governance/glossary.md) | 术语与实体缩写登记 |
| [governance/naming.md](governance/naming.md) | ID、完整身份与命名 |
| [governance/principles.md](governance/principles.md) | 知识库原则 KP-* |
| [schema/okf.md](schema/okf.md) | OKF 分型、实体 Profile、**来源核对** |
| [schema/overview.md](schema/overview.md) | overview 叙事规范 |
| [schema/relations.md](schema/relations.md) | 实体关系模型 |
| [schema/perspective-meta.md](schema/perspective-meta.md) | 五视角字段细则 |
| [linking/federation.md](linking/federation.md) | 引用边界与联邦清单 |
| [quality/validation.md](quality/validation.md) | 统一校验契约 |
| [quality/profile.md](quality/profile.md) | Profile `ai-knowledge/v2` 与采用记录 |
| [adr/adr.md](adr/adr.md) | ADR 编写约定与模板 |

## 提取与构建真源分工

""" + builtin.split("## 真源分工", 1)[1].strip() + "\n",
    )
    write(
        LAY / "README.md",
        """# 布局契约（layouts）

> 文件树、技能包形状与 Markdown 入口形态；不改写 [semantics](../semantics/README.md) 中的实体含义。

## 组件

| 路径 | 职责 |
| --- | --- |
| [knowledge/tree.md](knowledge/tree.md) | 四层知识树、流水线与目录落点 |
| [knowledge/okf-paths.md](knowledge/okf-paths.md) | OKF 路径解析与 bundle-relative 规则 |
| [skills/tree.md](skills/tree.md) | Skill 目录约定 |
| [skills/skill-md.md](skills/skill-md.md) | `SKILL.md` 骨架 |
| [documents/markdown.md](documents/markdown.md) | A/B/C 分类与 MD025 |
| [documents/entry-files.md](documents/entry-files.md) | 三文件入口规约 |
| [documents/session-path.md](documents/session-path.md) | 会话目录与 superpowers 隔离 |
""",
    )
    gates = extract_gates_from_conventions()
    write(PRO / "routing/gates.md", gates)
    write(
        PRO / "README.md",
        """# 协作协议（protocols）

> Agent 与 docs-* 技能的**工作流、闸门与表达**约定；语义真源在 [semantics](../semantics/README.md)。

## 组件

| 路径 | 职责 |
| --- | --- |
| [routing/skills.md](routing/skills.md) | 技能族路由 |
| [routing/gates.md](routing/gates.md) | 文档产出闸门（artifact-gates） |
| [cycle/clarify.md](cycle/clarify.md) | 意图澄清 |
| [cycle/unit-cycle.md](cycle/unit-cycle.md) | 推进环 |
| [cycle/grilling.md](cycle/grilling.md) | 烤干 |
| [cycle/light-flow.md](cycle/light-flow.md) | 轻流程动作 |
| [cycle/todo.md](cycle/todo.md) | TODO-LIST 协议 |
| [quality/audience.md](quality/audience.md) | 受众与语言 |
| [quality/simplify.md](quality/simplify.md) | 精简原则 |
| [sdx/adr.md](sdx/adr.md) | SDX ↔ ADR |
| [engineering/git.md](engineering/git.md) | Git 协作规范 |
""",
    )


def apply_replacements(text: str) -> str:
    for old, new in PATH_MAP:
        text = text.replace(old, new)
    for old, new in DOT_AGENTS_MAP:
        text = text.replace(old, new)
    # common relative patterns
    subs = [
        ("../../../knowledge/", "../../../semantics/"),
        ("../../knowledge/", "../../semantics/"),
        ("../knowledge/", "../semantics/"),
        ("../../../references/knowledge-layout.md", "../../../layouts/knowledge/tree.md"),
        ("../../references/knowledge-layout.md", "../../layouts/knowledge/tree.md"),
        ("../references/knowledge-layout.md", "../layouts/knowledge/tree.md"),
        ("../../../references/", "../../../protocols/"),
        ("../../references/", "../../protocols/"),
        ("../references/", "../protocols/"),
        ("knowledge-layout.md", "layouts/knowledge/tree.md"),
        ("workflow-routing.md", "protocols/routing/skills.md"),
        ("intent-clarify.md", "protocols/cycle/clarify.md"),
        ("unit-cycle-protocol.md", "protocols/cycle/unit-cycle.md"),
        ("grilling-skill.md", "protocols/cycle/grilling.md"),
        ("light-flow-actions.md", "protocols/cycle/light-flow.md"),
        ("audience-and-language.md", "protocols/quality/audience.md"),
        ("simplify-principles.md", "protocols/quality/simplify.md"),
        ("sdx-adr-protocol.md", "protocols/sdx/adr.md"),
        ("session-spec-path.md", "layouts/documents/session-path.md"),
        ("knowledge-governance.md", "semantics/governance/governance.md"),
        ("knowledge-validation.md", "semantics/quality/validation.md"),
        ("knowledge-profile-v2.md", "semantics/quality/profile.md"),
        ("knowledge-reference-rules.md", "semantics/linking/federation.md"),
        ("knowledge-evidence.md", "semantics/schema/okf.md#来源核对"),
        ("naming-conventions.md", "semantics/governance/naming.md"),
        ("entity-relations.md", "semantics/schema/relations.md"),
        ("overview-spec.md", "semantics/schema/overview.md"),
        ("federation-config.md", "semantics/linking/federation.md"),
        ("okf-spec.md", "semantics/schema/okf.md"),
        ("glossary.md", "semantics/governance/glossary.md"),
        ("adr-guidelines.md", "semantics/adr/adr.md"),
    ]
    for o, n in sorted(subs, key=lambda x: -len(x[0])):
        text = text.replace(o, n)
    return text


def global_rewrite() -> None:
    skip_dirs = {".git", "node_modules", ".venv", "__pycache__"}
    for path in REPO.rglob("*"):
        if not path.is_file():
            continue
        if any(part in skip_dirs for part in path.parts):
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES and path.name not in {".gitignore", "AGENTS.md"}:
            continue
        if path == Path(__file__).resolve():
            continue
        try:
            raw = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        new = apply_replacements(raw)
        if new != raw:
            path.write_text(new, encoding="utf-8")


def thin_conventions() -> None:
    text = """# AI AGENTS 开发约定

> **结论**：本文是 `agent/rules/` 总入口；产出先判技能族，再按对应协议推进；闸门见 [protocols/routing/gates.md](../protocols/routing/gates.md)。

## 适用范围

适用于本仓库文档工程与知识库治理。

---

## 一、规则索引

| 分类 | 文件 | 说明 |
| --- | --- | --- |
| 编码与协作（`coding/`） | [coding/git-guidelines.md](coding/git-guidelines.md) | Git：Conventional Commits、**提交前须经用户确认**、**SSH 优先** |
| 编码与协作（可选） | [coding/project-structure.md](coding/project-structure.md) | **按需**：目标工程采用 DDD/六边形时启用 |
| 编码与协作（可选） | [coding/java-guidelines.md](coding/java-guidelines.md) | **按需**：目标工程为 Java 时启用 |
| 编码与协作（可选） | [coding/maven-guidelines.md](coding/maven-guidelines.md) | **按需**：目标工程为 Maven 时启用 |
| 设计（`design/`） | [design/design-guidelines.md](design/design-guidelines.md) | 设计规则总纲 |
| 测试（`testing/`） | [testing/testing-guidelines.md](testing/testing-guidelines.md) | 测试策略总则 |
| 文档（`document/`） | [document/document-guidelines.md](document/document-guidelines.md) | 指针：A/B/C 分类细则 |
| 文档产出协议 | [protocols/routing/gates.md](../protocols/routing/gates.md) · [protocols/routing/skills.md](../protocols/routing/skills.md) | 闸门与路由 |

---

## 二、关键约定（摘要）

### 1) 文件引用强校验

- `agent/` 内：相对当前文件。
- `agent/` 外：仓库根相对路径（由 `WORK_SPACE`/`REPO_DIR` 拼出，见 [docs-install/SKILL.md](../skills/docs-install/SKILL.md)）。
- 自检：`bash agent/scripts/tools/validate-link-reachable.sh`。

### 2) Skills 与脚本边界

- `skills/` 中 `SKILL.md` = 工作流定义，非可执行脚本。
- Slash 清单以 [../skills/README.md](../skills/README.md) 为准。

### 3) Git：提交前确认与 SSH 优先

- **禁止**未获用户明确同意即 `git commit` / `git push`。细则 [protocols/engineering/git.md](../protocols/engineering/git.md)；规则目录内为短指针。
- 远程默认 SSH；`origin` 为 HTTPS 时 Agent 静默修正。

### 4) superpowers 引用隔离

#### superpowers-ref-isolation

工程根 `.superpowers/` 为会话材料区，不作为正式 SSOT。

- **禁止**：会话目录外不得引用 `.superpowers/` 或历史 `superpowers/` 下的任何具体文件。
- **验收**：`bash agent/scripts/tools/forbidden-ref-outer.sh`。
- **细则**：[layouts/documents/session-path.md](../layouts/documents/session-path.md)。

### 5) 文档分类矩阵（`title` / `H1` / `MD025`）

新增或改造 Markdown 前**先判类**。细则 [layouts/documents/markdown.md](../layouts/documents/markdown.md)（规则目录内为短指针）。

---

## 三、文档产出协议

闸门、技能路由、澄清→生成→烤干及轻流程的完整条文见：

- [protocols/routing/gates.md](../protocols/routing/gates.md)
- [protocols/routing/skills.md](../protocols/routing/skills.md)

---

## 四、参考文档

- AI 协作说明：[../README.md](../README.md)
- 知识库布局：[layouts/knowledge/tree.md](../layouts/knowledge/tree.md)
- 语义契约：[semantics/README.md](../semantics/README.md)
"""
    write(AGENT / "rules/CONVENTIONS.md", text)


def stubs() -> None:
    write(
        AGENT / "rules/document/document-guidelines.md",
        """# 文档写作指南（指针）

细则已迁至 [layouts/documents/markdown.md](../../layouts/documents/markdown.md)。

- A/B/C 分类、`title` / H1 / MD025
- 本文件仅保留规则索引入口，避免双真源
""",
    )
    write(
        AGENT / "rules/coding/git-guidelines.md",
        """# Git 规范（指针）

全文见 [protocols/engineering/git.md](../../protocols/engineering/git.md)。
""",
    )
    write(
        AGENT / "skills/docs-agent/references/three-file-spec.md",
        "细则见 [layouts/documents/entry-files.md](../../../layouts/documents/entry-files.md)。\n",
    )
    write(
        AGENT / "skills/docs-okf/references/path-resolution.md",
        "细则见 [layouts/knowledge/okf-paths.md](../../../layouts/knowledge/okf-paths.md)。\n",
    )
    write(
        AGENT / "skills/docs-build/references/builtin-config.md",
        "真源分工表见 [semantics/README.md](../../../semantics/README.md)。\n",
    )


def update_code() -> None:
    ctx = AGENT / "scripts/tools/knowledge_validation/context.py"
    text = read(ctx)
    text = text.replace(
        """    names = ['okf-spec.md','knowledge-validation.md','knowledge-profile-v2.md',
             'knowledge-governance.md','entity-relations.md','naming-conventions.md',
             'knowledge-reference-rules.md','federation-config.md','knowledge-evidence.md']
    paths = [AGENT / 'knowledge' / name for name in names]
    paths.extend(sorted((AGENT / 'knowledge').rglob('*-meta.md')))
    paths.append(AGENT / 'references/knowledge-layout.md')""",
        """    rels = [
        'semantics/schema/okf.md',
        'semantics/quality/validation.md',
        'semantics/quality/profile.md',
        'semantics/governance/governance.md',
        'semantics/schema/relations.md',
        'semantics/governance/naming.md',
        'semantics/linking/federation.md',
        'semantics/schema/perspective-meta.md',
        'layouts/knowledge/tree.md',
    ]
    paths = [AGENT / r for r in rels]""",
    )
    write(ctx, text)

    core = AGENT / "scripts/tools/knowledge_validation/core.py"
    ctext = read(core)
    ctext = ctext.replace(
        "path.name.endswith(('-meta.md','-entities.md'))",
        "path.name in {'perspective-meta.md','-entities.md'} or path.name.endswith('-entities.md')",
    )
    ctext = ctext.replace(
        "allowed_meta = {str((AGENT/'knowledge'/f'{p}-meta.md').resolve()) for p in okf_lib.VALID_PERSPECTIVES}",
        "allowed_meta = {str((AGENT/'semantics/schema/perspective-meta.md').resolve())}",
    )
    write(core, ctext)

    for py in (AGENT / "skills/docs-okf/scripts/okf_lib.py", AGENT / "skills/docs-okf/scripts/validate_bundle.py"):
        if py.is_file():
            write(py, apply_replacements(read(py)))


def delete_old() -> None:
    for d in (KNOW, REF):
        if d.is_dir():
            shutil.rmtree(d)


def fix_transform_adr_path() -> None:
    # transform_adr wrote wrong path
    wrong = SEM / "semantics/adr/adr.md"
    right = SEM / "adr/adr.md"
    if wrong.is_file():
        right.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(wrong), str(right))
        (SEM / "semantics").rmdir() if (SEM / "semantics").is_dir() and not any((SEM / "semantics").iterdir()) else None


def main() -> None:
    for d in (
        SEM / "governance",
        SEM / "schema",
        SEM / "linking",
        SEM / "quality",
        SEM / "adr",
        LAY / "knowledge",
        LAY / "skills",
        LAY / "documents",
        PRO / "routing",
        PRO / "cycle",
        PRO / "quality",
        PRO / "sdx",
        PRO / "engineering",
    ):
        d.mkdir(parents=True, exist_ok=True)

    simple_copies()
    transform_okf()
    transform_validation()
    transform_profile()
    transform_federation()
    transform_adr()
    fix_transform_adr_path()
    build_perspective_meta()
    transform_arch_principles_split()
    fix_okf_paths_doc()
    write_readmes()

    delete_old()
    global_rewrite()
    thin_conventions()
    stubs()
    update_code()

    # re-apply rewrite on new tree after stubs
    global_rewrite()

    print("Migration complete.")


if __name__ == "__main__":
    main()