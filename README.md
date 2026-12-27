# AI Knowledge Base Framework

> **企业级元知识底座**：SSOT + 联邦治理，为 AI Agent 提供结构化知识与协作规范。

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)
[![Maintenance](https://img.shields.io/badge/Maintained%3F-yes-green.svg)](https://github.com/oleewen/ai-knowledge/graphs/commit-activity)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](agent/modules/knowledge/ontology/model/contracts/governance.md)

本仓提供四层知识库模板、Agent 协作资源及 Bash/Python 工具，用于在目标工程建立知识库与协作环境。Agent 契约见 [AGENTS.md](AGENTS.md)；知识地图 [INDEX-GUIDE.md](INDEX-GUIDE.md)；快速开始见 [quick-start.md](quick-start.md)。

---

## 简介

| 价值 | 要点 |
| --- | --- |
| SSOT | 实体按层首次定义，通过 **ID** 与规定链接引用 |
| Skills 链 | `kn-*` 构建 × `sdx-*` 交付；产物上行归并 |
| 联邦 | 企业 → 业务 → 系统 → 应用；link 建联与检查 / Git 更新 / distill 上行 |
| Agent 友好 | Rules + Skills；Markdown + YAML + Git |

### 为何需要

Agent = LLM + Harness。平台给模型与工具，**工程知识**须由团队以 SSOT + Skills 供给；否则知识缺失/散落/冲突/老化会逼 Agent 靠猜。本仓用契约 + 索引按需下钻，替代碰运气检索。细节与约束见 [AGENTS.md](AGENTS.md)。

---

## 四层联邦架构

| 层级 | 目录 | 职责 |
| --- | --- | --- |
| **企业** | [enterprise/](enterprise/README.md) | 顶层架构（VC/VS/BD/BSD/EC/BU/BS/BI/TC）；`business-slots/business-{NAME}/` |
| **业务** | [business/](business/README.md) | 交付包 业务方案；`system-slots/system-{NAME}/` |
| **系统** | [system/](system/README.md) | 五视角；`application-slots/application-{NAME}/` |
| **应用** | [application/](application/README.md) | 实现细节与实体 SSOT |

- **SSOT**：实体只在规定层首次定义；范围见 [INDEX-GUIDE.md §三](INDEX-GUIDE.md#三四层知识库)。
- **联邦**：parent 仅 `application → system → business → enterprise`；每个下级最多一个直接父级。企业不直管系统。
- **闭环**：knowledge ← 归档。阶段目录：企业 `domains/`；业务 `solutions/`；系统/应用 `analysis/` → `srs/` → `requirements/`。

元模型入口：[enterprise/DESIGN.md](enterprise/DESIGN.md) · [business/DESIGN.md](business/DESIGN.md) · [system/DESIGN.md](system/DESIGN.md) · [application/DESIGN.md](application/DESIGN.md)；语义 SSOT：[modules/knowledge/ontology/model/contracts/governance.md](agent/modules/knowledge/ontology/model/contracts/governance.md)。

---

## 领域文档约定

### 阅读顺序

1. 通过仓库知识地图定位相关领域。
2. 阅读公共术语表及相关领域文档。
3. 查找适用范围内的 ADR 及决策台账。

### 术语表

复用 `agent/modules/knowledge/ontology/model/contracts/glossary.md`。

规格、任务、设计及测试统一使用已定义的领域术语。
发现术语缺口时记录待确认事项。

### 架构决策记录

按照决策作用域查阅以下目录。

- `enterprise/adr/`
- `business/adr/`
- `system/adr/`
- `application/adr/`

先查阅 CONTEXT.md 决策台账，再读取相关 ADR 正文。

### 冲突处理

遵循已生效的架构决策。
新方案与已有决策冲突时，明确指出冲突及重新评估的理由。
禁止静默覆盖已确认的决策。

### 文档缺失

缺少可选领域材料时继续处理。
涉及事实判断或决策依据时，明确标记未核实范围。

---

## 从零选型

**口诀**：有应用仓 → bootstrap + build；有多应用 → 系统 link + Git 更新 + distill；有多系统 → 业务层再 hop；仅有非结构化文档 → extract → archive → build。

场景 A–D 逐步操作见 [quick-start.md](quick-start.md)。

---

## 快速开始

规格驱动开发见 [sdd](agent/skills/sdd/SKILL.md)。

**预备**：Bash 5.0+、Git；测试与校验需要 Python 3.10+（推荐 3.12）。执行 `bash agent/dev/testing/bootstrap-env.sh` 会在仓内创建 `.venv` 并安装测试依赖；运行入口会自动选择 Bash 5+ 与 Python 3.12。`kn-ontology` 另可用 `bash agent/modules/knowledge/ontology/cli/scripts/install-deps.sh` 安装运行依赖。推荐 `rsync`（脚本可回退 `cp`），路径改写需要 Perl。支持 macOS、Linux、Windows Git Bash；macOS 自带 Bash 3.2 不满足。Windows 须能创建真实软链（开发者模式或符号链接权限，且 `git config core.symlinks true`）；`*.sh` 保持 LF。

### 1. 手动安装（克隆后执行）

```bash
git clone https://github.com/oleewen/ai-knowledge.git
cd ai-knowledge
bash agent/skills/agent-install/scripts/agent-install.sh --agents=cursor --workspace "$HOME/workspaces" --dry-run
```

默认 `--scope=a` 安装全部运行模块、默认技能和 CLI。仅选技能用 `s`，仅选模块用 `m` 并指定包名（如 `--packages core/engineering/contracts`），仅装 CLI 用 `c`。发布技能须显式选择。见[安装参数](agent/skills/agent-install/references/parameters.md)。

即使只选一个 IDE，也要核对全局历史迁移。真实写入须由操作者明确授权后手动去掉 `--dry-run`。仅当旧项有变更时，另传 `--approve-migration <摘要>`，使用同一次预览的摘要。详见[迁移授权与保护](agent/skills/agent-install/references/gates.md)。

完成 Agent 安装后，再预览知识库安装。元库和目标工程都须位于同一 `WORK_SPACE` 内；已有可用 Agent 树和工作区配置时可直接执行这一步。

```bash
python3 -B agent/skills/kb-install/scripts/install.py preview --target "$HOME/workspaces/your-project/docs" --identity your-project --layer application --source "$PWD" --repo-dir "$HOME/workspaces/your-project" --agent-root "$PWD/agent"
```

### 2. 远程 Bootstrap（无需克隆）

```bash
cd "$HOME/workspaces/your-project"
curl -sL "https://raw.githubusercontent.com/oleewen/ai-knowledge/main/bootstrap.sh" | bash -s -- --doc-target "$HOME/workspaces/your-project/docs" --agents cursor,trae --preview
```

上例用 `--preview` 预览 Agent 阶段。涉及历史迁移时，按上节从元库手动执行获批计划。无迁移时，获授权后去掉 `--preview` 实跑。双轨按 Agent → 知识库执行；元库保留在 `WORK_SPACE/ai-knowledge` 供后续更新。已有元库时传 `--meta PATH` 直接复用；默认目标目录已存在则停止，不覆盖。仅装 Agent 可用 `--components=agent`，仅初始化知识库可用 `--components=docs`（需已有 Agent 前置）。

### 3. Agent 自动化安装

> 根据 [ai-knowledge README](https://github.com/oleewen/ai-knowledge) 的说明，初始化知识库到当前工程 `./docs`。

技术栈与仓库元信息见 [INDEX-GUIDE.md](INDEX-GUIDE.md) §1.2。

---

## 项目结构

> 按 [INDEX-GUIDE.md §2.1](INDEX-GUIDE.md#21-顶层职责) 摘录；安装入口为 [bootstrap.sh](bootstrap.sh)。

```text
./
├── README.md / AGENTS.md / INDEX-GUIDE.md / quick-start.md
├── TODO-LIST.md
├── bootstrap.sh          # agent-install → kb-install
├── enterprise/              # knowledge/、domains/、adr/、business-slots/
├── business/             # knowledge/、solutions/、adr/、system-slots/
├── system/               # knowledge/、analysis/、srs/、requirements/、adr/、application-slots/
├── application/          # knowledge/、analysis/、srs/、requirements/、adr/
├── agent/                # modules/、skills/、dev/
└── .docsconfig           # 当前 DOC_DIR=enterprise · KNOWLEDGE_TYPE=meta
```

四层的 overview 均位于 `knowledge/overview/`。`.docsconfig` 已被 Git 跟踪；配置约定见 [INDEX-GUIDE.md §1.2](INDEX-GUIDE.md#12-元信息)。

---

## Agent 工作流

`kb-*` / `kn-*` / `doc-*` 维护知识库与文档，`sdx-*` 产出规约；知识索引与查询见 `/kn-ontology`。推进口径与禁止事项见 [AGENTS.md](AGENTS.md)；Skill 清单仅 [agent/skills/README.md](agent/skills/README.md)。场景分步 [quick-start.md](quick-start.md)。

企业域图使用 `/sdx-domain-division`，业务分析使用 `/sdx-solution`；下图需求交付链面向系统/应用。DSD 属于应用详设；TDS 可面向系统或应用，缺少 DSD 时须确认仅设计 PRD 支持的业务行为用例。产物依赖见 [quick-start.md 场景 B](quick-start.md#场景-b新交付多应用-中央知识库)。

```mermaid
flowchart TD
    subgraph KB["知识库构建链 kn-*"]
        direction LR
        KB_APP["application"] -. 只读引用 .-> KB_SYS["system"] -. 只读引用 .-> KB_SLN["business"] -. 只读引用 .-> KB_CO["enterprise"]
        KB_APP -. distill .-> KB_SYS -. distill .-> KB_业务方案 -. distill .-> KB_CO
    end
    subgraph RD["需求交付链 sdx-*"]
        direction LR
        RD1["/sdx-analysis → /sdx-srs"] -->         RD2["/sdx-prd → /sdx-architecture → /sdx-fsd"]
        RD2 --> RD3["应用 /sdx-design"] --> RDT["系统 / 应用 /sdx-test"]
        RD2 --> RDT
    end
    RD -. 知识提纯 .-> KB
    KB --> RD
```

---

## 文档导航

| 需求 | 文档 |
| --- | --- |
| 从零落地（场景 A–D） | [quick-start.md](quick-start.md) |
| 知识地图 / 快速开始 | [INDEX-GUIDE.md](INDEX-GUIDE.md) · [quick-start.md](quick-start.md) |
| Agent 契约与查阅顺序 | [AGENTS.md](AGENTS.md) |
| 四层设计入口 | [enterprise/DESIGN.md](enterprise/DESIGN.md) · [business/DESIGN.md](business/DESIGN.md) · [system/DESIGN.md](system/DESIGN.md) · [application/DESIGN.md](application/DESIGN.md) |
| 四层语义 SSOT | [modules/knowledge/ontology/model/contracts/governance.md](agent/modules/knowledge/ontology/model/contracts/governance.md) |
| 初始化脚本 | [bootstrap.sh](bootstrap.sh)、[agent/skills/kb-install/SKILL.md](agent/skills/kb-install/SKILL.md)、[agent/skills/agent-install/SKILL.md](agent/skills/agent-install/SKILL.md) |
| 共享推进契约 | [collaboration](agent/modules/core/collaboration/contracts/README.md) · [writing](agent/modules/core/writing/contracts/README.md) |
| 根索引完成基线 | [INDEX-GUIDE.md §6.3](INDEX-GUIDE.md#63-维护规则)（文内时间锚点） |
| Skill 清单 | [agent/skills/README.md](agent/skills/README.md) |

---

## 参与贡献

1. [INDEX-GUIDE.md](INDEX-GUIDE.md) — 路径地图  
2. [application/DESIGN.md](application/DESIGN.md)（或 enterprise/business/system 同名）— 层设计入口  
3. [modules/knowledge/ontology/model/contracts/governance.md](agent/modules/knowledge/ontology/model/contracts/governance.md) — 四层语义、首次定义与贡献门禁  
4. [AGENTS.md](AGENTS.md) — 仓库级禁止项与查阅顺序  

**许可**：Apache-2.0（根目录暂无 `LICENSE` 文件；badge 链 OSI 条文）。
