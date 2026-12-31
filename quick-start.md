# 从零起步构建知识库

> **定位**：落地操作指南；执行规则以各技能及共享协议为准。概念见 [README.md](README.md)；元模型见 [knowledge-governance](agent/modules/knowledge/ontology/model/contracts/governance.md)。

---

## 选型

**口诀**（与 [README 从零选型](README.md#从零选型) 同口径）：有应用仓 → bootstrap + build；有多应用 → 系统 link + Git 更新 + distill；有多系统 → 业务层再 hop；仅有非结构化文档 → extract → archive → build。

| 场景 | 适用 | 一句话 |
| --- | --- | --- |
| **A** | 单一应用，无联邦 | 应用仓 standalone，建 SSOT + 按需 SDX（含 `/sdx-analysis`） |
| **B** | 新交付（多应用）+ 上层业务知识库 | 先业务/系统需求与概设，再应用库详设 |
| **C** | 在运多应用 + 上层业务知识库 | 先各应用 SSOT，再三跳 link/distill/archive |
| **D** | 仅有 Wiki/协作文档等非结构化材料 | overview 缓冲区 → archive → build |

脚本参数见 [agent/skills/kb-init/SKILL.md](agent/skills/kb-init/SKILL.md)、[kb-link](agent/skills/kb-link/SKILL.md) 与 [kb-migrate](agent/skills/kb-migrate/SKILL.md)；双轨自动化见 [bootstrap.sh](bootstrap.sh)。全新环境先安装 Agent 并配置 `WORK_SPACE`，再初始化知识库；已有 Agent 前置时可直接初始化。bootstrap 的 `--meta PATH` 可复用已有元库，未指定时将元库保留在 `WORK_SPACE/ai-knowledge`。

产物分工：[kn-index](agent/skills/kn-index/SKILL.md) 按知识库类型维护目录驱动 `INDEX-GUIDE.md` 与文内增量锚点（模板见 [enterprise INDEX 模板](agent/modules/knowledge/indexing/navigation/assets/index-guide-templates/enterprise.md)）；[kn-build](agent/skills/kn-build/SKILL.md) 管本层首次定义实体、视角 README 与 `INDEX-GUIDE.md` 实体导航块；结构校验由统一知识校验与 `kn-ontology` 负责；不再生成目录入口专用产物或可视化产物。下文 `/docs` 为示例，实际路径由 `kb-init --target` 指定；每个库根以 `knowledge.yaml` 保存身份、层级与关系，不再使用槽位或同步状态。

---

## 场景 A：独立应用系统

**目标**：单一应用仓建 SSOT，无需系统/业务/企业联邦。

```mermaid
flowchart LR
    S((开始))
    Z((结束))

    subgraph KB["知识库构建"]
        direction LR
        A["/agent-install → /kb-init<br/>应用知识库"]
        B["/kn-index<br/>产出：INDEX-GUIDE.md"]
        F["/kn-agent<br/>生成 AGENTS｜README"]
        C["/kn-build<br/>产出：本层实体与视角导航"]

        A --> B --> F --> C
    end

    subgraph RD["需求交付"]
        direction LR
        D["/sdx-*<br/>需求分析设计交付"]
    end

    subgraph CHG["变更闭环"]
        direction LR
        E["git log / git diff<br/>变更溯源"]
    end

    S --> A
    C --> D --> E --> Z
    E -.-> B
```

| 步骤 | 动作 | 产出 |
| --- | --- | --- |
| 1 | 先满足 `/agent-install` 前置，再 `/kb-init`（层级 `application`） | 应用 `/docs` 骨架 + `knowledge.yaml` + Agent |
| 2 | `/kn-index`（完成 spec 与 gate 确认）+ `/kn-agent` | `INDEX-GUIDE.md`、`README.md`、`AGENTS.md` |
| 3 | `/kn-build` | 本层实体、视角 README、INDEX 实体导航 |
| 4 | 需求交付按需：`/sdx-analysis` → `/sdx-srs` → `/sdx-prd` → `/sdx-architecture` → `/sdx-fsd` → `/sdx-design` → `/sdx-test` | `ANALYSIS` / `SRS` / `PRD` / `ASD` / `FSD` / `DSD` / `TDS` |
| 5 | `git log` / `git diff` + 定期 `/kn-index` | 变更可追溯 |

---

## 场景 B：新交付（多应用）+ 中央知识库

**目标**：企业 `domains/`、业务 `solutions/`、系统 `analysis/`→`srs/`→`requirements/` 分层写；应用库承接详设。七章需求分析由 `/sdx-analysis` 写在系统/应用。

```mermaid
flowchart LR
    S((开始))

    subgraph SYS["上层业务知识库"]
        direction LR
        S0["bootstrap<br/>安装知识库"]
        S2["/kn-index<br/>产出：INDEX-GUIDE.md"]
        S3["/kn-agent<br/>生成 AGENTS｜README"]
        S4["/kn-build<br/>产出：本层实体与视角导航"]
        S5["业务：/sdx-solution"]
        SC["企业：/sdx-domain-division"]
        S6["系统：/sdx-analysis → /sdx-srs"]
        S7["/sdx-prd<br/>产出：产品设计文档"]
        S8["/sdx-architecture<br/>产出：概要设计文档"]
        S9["git log / git diff<br/>变更溯源"]
        S10["中央概设规约<br/>供应用只读引用"]

        S0 --> S2 --> S3 --> S4
        S4 --> SC
        S4 --> S5
        S4 --> S6 --> S7 --> S8 --> S9 -.-> S2
        S8 --> S10
    end

    subgraph APP["应用库接入"]
        direction LR
        A0["bootstrap<br/>安装应用知识库 · 多应用模式"]
        A1["/kn-index<br/>产出：INDEX-GUIDE.md"]
        A2["/kn-agent<br/>生成 AGENTS｜README"]
        A3["/kn-build<br/>产出：本层实体与视角导航"]
        A4["/sdx-design<br/>产出：详细设计文档"]
        A5["/sdx-test<br/>产出：测试设计文档"]
        A6["git log / git diff<br/>变更溯源"]

        AL["/kb-link<br/>登记系统与应用"]
        AI["已确认的实现工作流"]
        A0 --> AL --> A1 --> A2 --> A4 --> A5 --> AI --> A3 --> A6
        A1 <-.-> A6
    end

    S --> S0
    S --> A0
    S10 --> A4
    A6 --> Z((结束))
```

### 阶段一：上层业务知识库 — 分层需求分析设计

| 步骤 | 动作 | 产出 |
| --- | --- | --- |
| 1 | 先满足 Agent 前置，再 `/kb-init` 按层 `enterprise` / `business` / `system` | `/docs` 骨架 + `knowledge.yaml` |
| 2 | `/kn-index` + `/kn-agent`，再 `/kn-build` | 本层索引地图、根入口、本层实体与视角导航 |
| 3 | 企业：`/sdx-domain-division`。业务：`/sdx-solution`。系统/应用：`/sdx-analysis` → `/sdx-srs` → `/sdx-prd` → `/sdx-architecture` → `/sdx-fsd` | `DOMAIN-*` / `SOLUTION` / `ANALYSIS` / `SRS` / `PRD` / `ASD` / `FSD` |

系统分析可从原始需求开始，不以 SOLUTION 为前置。企业、业务、系统在各自知识库执行上述分支。

### 阶段二：应用库 — 引用概设、详设与开发

| 步骤 | 动作 | 产出 |
| --- | --- | --- |
| 1 | 先满足 Agent 前置，再 `/kb-init` 初始化应用库，随后 `/kb-link` 登记系统与应用关系 | 应用 `/docs` + `knowledge.yaml` 双边关系 |
| 2 | `/kn-index` + `/kn-agent` 后，按 [只读消费契约](agent/modules/sdx/architecture/contracts/central-spec.md) 定位并确认中央 ASD/FSD（功能规约落 `{DOC_DIR}/requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/fsds/`） | HTTP 来源链接与确认内容基线 |
| 3 | 规约详细设计链路：`/sdx-design` → `/sdx-test` | `DSD`、`TDS` |
| 4 | 使用当前工程已安装并确认的实现工作流 | 代码实现 + 规格归档 |
| 5 | `/kn-build`（按需） | 本层实体、视角 README、INDEX 实体导航 |

应用库统一通过 `kb-init --layer application` 初始化；与其他库的归属与引用由 `/kb-link` 预览并按授权维护，不复制上层正文或维护槽位。

### 阶段三：变更溯源与索引

| 步骤 | 动作 | 产出 |
| --- | --- | --- |
| 1 | `git log` / `git diff` | 变更历史（仓内 commit） |
| 2 | `/kn-index`（增量，完成 gate 确认） | `INDEX-GUIDE.md` 与文内增量锚点对齐、可追溯 |

---

## 场景 C：在运多应用 + 中央知识库

**目标**：先各应用落地 SSOT，再按 `application → system → business → enterprise` 上行聚合，再接分层 SDX。

```mermaid
flowchart LR
    S((开始))

    subgraph APP["应用知识库"]
        direction LR
        subgraph APP_KB["应用知识库构建"]
            direction LR
            A0["bootstrap<br/>安装应用知识库"]
            A1["/kn-index<br/>产出：INDEX-GUIDE.md"]
            A2["/kn-agent<br/>生成 AGENTS｜README"]
            A3["/kn-build<br/>产出：本层实体与视角导航"]

            AX["按需准备 overview → extract<br/>核实后 archive"]
            A0 --> A1 --> A2 --> A3
            A2 -.-> AX -.-> A3
        end

        subgraph DSD["详细交付链路"]
            direction LR
            D0["/sdx-*<br/>产出：详细设计文档"]
        end

        subgraph APP_CHG["变更闭环"]
            direction LR
            D["git log / git diff<br/>变更溯源"]
        end

        D0 --> D
    end

    subgraph CENTRAL["中央知识库"]
        direction LR
        subgraph CEN_AGG["中央知识库构建"]
            direction LR
            C0["bootstrap<br/>安装系统/业务/企业库"]
            C1["/kn-index<br/>产出：INDEX-GUIDE.md"]
            C2["/kn-agent<br/>生成 AGENTS｜README"]
            C3["/kb-link<br/>知识库建联"]
            C4["各仓 Git 更新<br/>/kb-link view 核对关系"]
            C6["/kn-distill<br/>知识蒸馏"]
            C7["/kn-archive<br/>知识归档"]

            C0 --> C1 --> C2 --> C3 --> C4 --> C6 --> C7
        end

        subgraph CEN_SDX["需求分析设计"]
            direction LR
            S0["按知识层选择交付流程"]
            SC["企业：/sdx-domain-division"]
            SS["业务：/sdx-solution"]
            SY["系统：analysis → feature → prd → architect"]
            S1["系统 ASD/FSD<br/>供应用只读引用"]

            S0 --> SC
            S0 --> SS
            S0 --> SY --> S1
        end

        subgraph CEN_CHG["变更闭环"]
            direction LR
            H["git log / git diff<br/>变更溯源"]
        end

        C1 <-.-> H
        S1 --> H
        SC --> H
        SS --> H
    end

    S --> A0
    S --> C0
    A3 ---> C4
    A3 -.-> D0
    C7 --> S0
    S1 --> D0
    D -.-> A1
    H --> Z((结束))
    D --> Z
```

### 阶段一：现存应用构建知识库

| 步骤 | 动作 | 产出 |
| --- | --- | --- |
| 1 | 先满足 Agent 前置，再为各应用 `/kb-init`（层级 `application`） | 应用 `/docs` 骨架 + `knowledge.yaml` + Agent |
| 2 | `/kn-index`（完成 spec 与 gate 确认）+ `/kn-agent` | `INDEX-GUIDE.md`、`README.md`、`AGENTS.md` |
| 3 | 按需从非结构化源 `/kn-extract`，核实后 `/kn-archive`；overview 前置见场景 D | overview 第三列 delta 与已归档章节 |
| 4 | `/kn-build` | 各应用本层实体、视角 README、INDEX 实体导航 |
| 5 | `git log` / `git diff` | 各应用仓变更历史 |

### 阶段二：上层业务知识库 — 三跳登记、检查、蒸馏、归档

| 步骤 | 动作 | 产出 |
| --- | --- | --- |
| 1 | 先满足 Agent 前置，再 `/kb-init` 层级 `system` / `business` / `enterprise` | 各层 `/docs` + `knowledge.yaml` |
| 2 | `/kn-index` + `/kn-agent` | 各层索引入口 |
| 3 | `/kb-link`：系统←应用、业务←系统、企业←业务 | `knowledge.yaml` 双边 parent/children 关系 |
| 4 | 各下级仓按普通 Git 工作流更新；`/kb-link view` 核对关系状态 | 关系声明与实际库一致、异常可定位 |
| 5 | 在系统、业务、企业目标仓逐跳 `/kn-distill`；按各仓实际 DOC_DIR、知识层与源名称执行，见 [工作流](agent/skills/kn-distill/references/workflow.md) | 各层 `{NAME}-overview.md` 第三列 |
| 6 | `/kn-archive`（核实后） | 落入该层 `knowledge/` 视角章节 |

### 阶段三：分层需求分析、概要设计

| 步骤 | 动作 | 产出 |
| --- | --- | --- |
| 1 | 业务 `/sdx-solution`；系统/应用 `/sdx-analysis` → `/sdx-srs` → `/sdx-prd` → `/sdx-architecture` → `/sdx-fsd`；企业仅 `/sdx-domain-division` | `SOLUTION` / `ANALYSIS` / `SRS` / `PRD` / `ASD` / `FSD` / `DOMAIN-*` |

### 阶段四：应用库详设、开发与变更

| 步骤 | 动作 | 产出 |
| --- | --- | --- |
| 1 | 按 [只读消费契约](agent/modules/sdx/architecture/contracts/central-spec.md) 确认各应用的中央规约来源 | HTTP 来源链接与确认内容基线 |
| 2 | 规约详细设计链路：`/sdx-design` → `/sdx-test` | `DSD`、`TDS` |
| 3 | 使用当前工程已安装并确认的实现工作流 | 代码实现 + 规格归档 |
| 4 | 各仓 Git 更新与溯源 + `/kb-link --check` + 三跳 `/kn-distill` | 联邦镜像与各层 overview 全量对齐 |
| 5 | `/kn-index`（增量，完成 gate 确认） | 各库 `INDEX-GUIDE.md` 与文内增量锚点更新 |

---

## 场景 D：从现存文档抽取结构化知识库

**目标**：仅有 Wiki / 协作文档等非结构化材料；overview 作缓冲区，再抽成 SSOT。

```mermaid
flowchart LR
    S((开始))
    subgraph LEGACY["知识库链路"]
        subgraph SRC["知识库构建"]
            direction LR
            A["bootstrap<br/>安装知识库"]
            B["/kn-index<br/>产出：INDEX-GUIDE.md"]
            G["/kn-agent<br/>生成 AGENTS｜README"]

            O["准备 overview<br/>核实关键词附录"]
            A --> B --> G --> O
        end

        subgraph EXTRACT["知识提纯"]
            direction LR
            C["/kn-extract<br/>知识提炼"]
            D["核实与烤干<br/>术语、边界及内容纠错"]
            E["/kn-archive<br/>知识归档"]
            F["/kn-build<br/>产出：本层实体与视角导航"]

            C --> D --> E --> F
        end

        subgraph DEP["变更闭环"]
            direction LR
            H["git log / git diff<br/>变更溯源"]

            F --> H
        end
    end
    S --> A
    O --> C
    H -.-> B
    H --> Z((结束))
```

### 阶段一：安装、盘点源、写入 overview

| 步骤 | 动作 | 产出 |
| --- | --- | --- |
| 1 | 先满足 Agent 前置，再 `/kb-init` 按实际知识层初始化 | `/docs` 骨架 + `knowledge.yaml` + Agent |
| 2 | `/kn-index`（完成 spec 与 gate 确认）+ `/kn-agent` | `INDEX-GUIDE.md`、`README.md`、`AGENTS.md` |
| 3 | 复制该层 overview 模板为 `{NAME}-overview.md`，核实关键词附录；缺失时先 `/kn-tag` | overview 骨架与关键词附录 |
| 4 | `/kn-extract` 段落筛选提炼入第三列 | overview 第三列草稿 |

### 阶段二：核实归档与实体

| 步骤 | 动作 | 产出 |
| --- | --- | --- |
| 1 | 人工核实高优先级行（先术语与边界，再流程与接口） | 可归档条目 |
| 2 | `/kn-archive` | 知识落入该层 `knowledge/{perspective}/chapters/`（应用 / 系统 / 业务 / 企业） |
| 3 | `/kn-build` | 本层实体、视角 README、INDEX 实体导航 |

> **原则**：overview → archive → entity，勿一步硬造 YAML。约定见 [knowledge-governance](agent/modules/knowledge/ontology/model/contracts/governance.md)、[knowledge-layout](agent/modules/knowledge/instance/contracts/storage.md)。

### 阶段三：变更溯源与按需需求交付

| 步骤 | 动作 | 产出 |
| --- | --- | --- |
| 1 | `git log` / `git diff` | 变更历史（仓内 commit） |
| 2 | `/kn-index`（增量，完成 gate 确认） | `INDEX-GUIDE.md` 与文内增量锚点对齐 |
| 3 | 按层交付：业务 `/sdx-solution`；系统/应用 `/sdx-analysis` → `/sdx-srs` → … → `/sdx-test`；企业 `/sdx-domain-division` | 对应阶段文档 |

---

## 相关文档

| 需求 | 文档 |
| --- | --- |
| 流程总览图 | [README.md — Agent 工作流](README.md#agent-工作流) |
| 元模型与实体层级 | [modules/knowledge/ontology/model/contracts/governance.md](agent/modules/knowledge/ontology/model/contracts/governance.md) |
| 初始化脚本 | [bootstrap.sh](bootstrap.sh)、[agent/skills/README.md](agent/skills/README.md) |
| Skill 清单 | [agent/skills/README.md](agent/skills/README.md) |
