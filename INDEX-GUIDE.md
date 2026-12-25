# ai-knowledge INDEX-GUIDE

> **最后更新**：2026-12-08
>
> **扫描**：`full` · `depth=2` · 仓库根单元；根仓候选 1,076 个，脚本统计与阅读边界见第六章。
>
> **定位**：面向维护者与 Agent 的目录驱动索引。先看顶层职责，再沿四层知识与 Agent 资源下钻。

---

## 一、概览与入口

### 1.1 速查表

| 需求 | 入口 | 职责 |
| --- | --- | --- |
| 项目说明 | [README.md](README.md) · [quick-start.md](quick-start.md) | 四层知识库、安装与接入场景 |
| 协作约定 | [AGENTS.md](AGENTS.md) | 角色、读取顺序与写入边界 |
| 企业知识库 | [enterprise/INDEX-GUIDE.md](enterprise/INDEX-GUIDE.md) · [enterprise/README.md](enterprise/README.md) | 业务域、领域架构与业务槽位 |
| 业务知识库 | [business/INDEX-GUIDE.md](business/INDEX-GUIDE.md) · [business/README.md](business/README.md) | 产品线与业务组合 |
| 系统知识库 | [system/INDEX-GUIDE.md](system/INDEX-GUIDE.md) · [system/README.md](system/README.md) | 业务、产品、应用与数据知识 |
| 应用知识库 | [application/INDEX-GUIDE.md](application/INDEX-GUIDE.md) · [application/README.md](application/README.md) | API、TBL、MW、CMP 与阶段材料 |
| Agent 资源 | [agent/README.md](agent/README.md) · [Skill 清单](agent/skills/README.md) | 语义、布局、协议、规则、技能、脚本与规格 |
| 安装编排 | [bootstrap.sh](bootstrap.sh) | 先安装 Agent，再初始化知识库 |
| 共享脚本与回归 | [agent/README.md](agent/README.md#运行入口) | foundation / tooling / 测试入口 |
| 未闭合事项 | [TODO-LIST.md](TODO-LIST.md) | 烤干待办 |

### 1.2 元信息

| 项 | 已核实内容 |
| --- | --- |
| 项目 | `ai-knowledge`，四层知识库模板与 Agent 协作资源元库 |
| 运行形态 | Markdown、YAML、Bash、Python；没有业务应用服务运行时 |
| 主要依赖 | 共享脚本要求 Bash 5+；Git、Python 3 用于版本、索引与校验；路径改写需要 Perl |
| 本机配置 | `.docsconfig`：`DOC_DIR=enterprise`、`KNOWLEDGE_TYPE=meta`；根指南是显式根单元 |
| 当前内容性质 | 四层包含 `EXAMPLE` 实体与阶段模板；示例不代表真实业务部署 |
| 本轮范围 | 仓库根；隐藏目录排除，隐藏配置文件 `.docsconfig` 保留 |
| 完成基线 | 文内 `indexing_finished_ms` 锚点；只有正文与链接验证通过后才更新 |

---

## 二、目录结构

### 2.1 顶层职责

```text
./
├── README.md / AGENTS.md / INDEX-GUIDE.md / quick-start.md
├── TODO-LIST.md / bootstrap.sh / .docsconfig
├── agent/
├── application/
├── system/
├── business/
└── enterprise/
```

| 顶层 | 职责 |
| --- | --- |
| `agent/` | AI 协作控制层：语义、布局、协议、规则、技能、共享脚本、Hooks 与设计规格 |
| `application/` | 应用层实现知识；首次定义 API、TBL、MW、CMP；APP/MS 由系统层首次定义 |
| `system/` | 系统层业务与产品知识；首次定义 BC、AGG、DE、VO、DMS、AB、EVT、PM、FT、FR、UC、SR、SYS、SC、APP、MS、DD、DS、ENT |
| `business/` | 业务层产品与方案知识；首次定义 BSD-L2、DC、SCN、BP、ACT、RR、BO、BR、BE、PD |
| `enterprise/` | 企业层业务、领域架构与业务槽位；首次定义 VC、VS、BD、BSD-L1、EC、BU、BS、BI、TC |
| 根文件 | 项目入口、协作契约、安装编排、待办与配置 |

### 2.2 文档边界

- 根指南负责跨层导航与 Agent 资源入口。
- 四层指南各自维护本层目录、知识视角、阶段材料和索引边界。
- 隐藏目录、缓存、构建产物、生成目录和外部软链目标不纳入目录事实。

---

## 三、四层知识库

| 层 | 本层首次定义 | 指南 |
| --- | --- | --- |
| 企业 | VC、VS、BD、BSD-L1、EC、BU、BS、BI、TC | [enterprise/INDEX-GUIDE.md](enterprise/INDEX-GUIDE.md) |
| 业务 | BSD-L2、DC、SCN、BP、ACT、RR、BO、BR、BE、PD | [business/INDEX-GUIDE.md](business/INDEX-GUIDE.md) |
| 系统 | BC、AGG、DE、VO、DMS、AB、EVT、PM、FT、FR、UC、SR、SYS、SC、APP、MS、DD、DS、ENT | [system/INDEX-GUIDE.md](system/INDEX-GUIDE.md) |
| 应用 | AC、API、TBL、PDS、MW、CMP | [application/INDEX-GUIDE.md](application/INDEX-GUIDE.md) |

实体 ID、字段与关系由各层 `knowledge/**` 维护；APP/MS 在系统层首次定义，应用层消费其身份。根指南只做跨层导航，不复制实体正文。

---

## 四、Agent 资源

| 目录 | 职责 |
| --- | --- |
| [agent/modules/knowledge/](agent/modules/knowledge/README.md) | 治理、实体关系、OKF、联邦与统一校验语义 |
| [agent/modules/core/writing/](agent/modules/core/writing/contracts/README.md) | 知识树、技能树、Markdown、入口文件与路径布局 |
| [agent/modules/core/collaboration/](agent/modules/core/collaboration/contracts/README.md) | 路由、澄清、推进、烤干、质量与交付协议 |
| [agent/modules/](agent/modules/core/engineering/contracts/CONVENTIONS.md) | 通用与目标工程规则 |
| [agent/skills/](agent/skills/README.md) | Skill 工作流、门禁、脚本与测试 |
| [agent/README.md · 运行入口](agent/README.md#运行入口) | foundation、tooling 与回归入口 |

以下入口用于维护知识库，不替代各层 `knowledge/**` 的事实源。

| 能力 | 入口 |
| --- | --- |
| 知识构建 | [kn-build](agent/skills/kn-build/SKILL.md) · [kn-extract](agent/skills/kn-extract/SKILL.md) · [kn-distill](agent/skills/kn-distill/SKILL.md) · [kn-archive](agent/skills/kn-archive/SKILL.md) · [kn-tag](agent/skills/kn-tag/SKILL.md) |
| 知识维护 | [doc-revise](agent/skills/doc-revise/SKILL.md) · [doc-merge](agent/skills/doc-merge/SKILL.md) · [doc-simplify](agent/skills/doc-simplify/SKILL.md) |
| 索引与校验 | [kn-index](agent/skills/kn-index/SKILL.md) · [kn-ontology](agent/skills/kn-ontology/SKILL.md) · [统一知识校验](agent/modules/knowledge/instance/cli/scripts/validate-knowledge.sh) |
| 安装与发布 | [agent-install](agent/skills/agent-install/SKILL.md) · [kb-install](agent/skills/kb-install/SKILL.md) · [kb-publish](agent/skills/kb-publish/SKILL.md) |
| 联邦与升级 | [kb-link](agent/skills/kb-link/SKILL.md) · [kb-upgrade](agent/skills/kb-upgrade/SKILL.md) |
| 需求交付 | [SDX 技能清单](agent/skills/README.md) |

知识正文写入统一执行 [写入即事实与冲突门禁](agent/modules/knowledge/authoring/contracts/write-as-fact.md)。`C` 只授权写入范围，不授权绕过事实冲突。

---

## 五、工具链与验证

| 工具 | 用途 |
| --- | --- |
| Bash 5+ / Git | 安装、配置、联邦与版本操作 |
| Python 3 / SQLite | 索引、OKF、校验与查询 |
| Perl | 路径改写 |
| 真实软链 | 联邦槽位与 Agent 安装树 |
| `rg` / `rsync` / `curl` | 检索、同步与网络获取 |
| Node / Playwright | 显式 OKF 浏览器测试；普通索引更新不依赖 |

验证入口：

| 检查 | 入口 |
| --- | --- |
| 维护检查 | [命令与运行条件](agent/dev/tooling/README.md) · [严格导航](agent/dev/tooling/tools/validate-guide.sh) |
| 独立架构审计 | [run.sh](agent/dev/architecture/run.sh) · [基线与退出码](agent/dev/architecture/README.md) |
| 本地链接 | [validate-link-reachable.sh](agent/dev/tooling/tools/validate-link-reachable.sh) |
| 统一知识校验 | [validate-knowledge.sh](agent/modules/knowledge/instance/cli/scripts/validate-knowledge.sh) |
| 知识索引与查询 | [kn-ontology](agent/skills/kn-ontology/SKILL.md) |
| 测试聚合 | [dev/testing/run.sh](agent/dev/testing/run.sh) |
| 索引锚点 | [scanning](agent/modules/knowledge/indexing/scanning/__init__.py) |

---

## 六、索引边界

### 6.1 覆盖范围

本轮 `full + depth=2` 选择仓库根单元。按索引脚本同一过滤规则辅助枚举，根仓候选 1,067 个；其中 `agent/` 868 个、`system/` 68 个、`enterprise/` 45 个、`business/` 44 个、`application/` 36 个、根文件 6 个。

`scripts/indexing.sh` 依据 `.docsconfig` 只枚举 `DOC_DIR=enterprise` 的 45 个候选，不能代表根仓覆盖。本指南只把已读取的目录职责、入口和实体层级写成导航事实；`depth=2` 不宣称逐文件精读，也不宣称 `depth=3` 覆盖。

### 6.2 排除列表

| 排除项 | 原因 |
| --- | --- |
| 隐藏目录 | 会话材料、缓存与工具状态不作为知识事实源 |
| `.sdd/`| 本地会话材料不跨目录进入索引 |
| 缓存、构建产物、生成目录 | 不作为稳定事实源 |
| 外部软链目标 | 不跨库扫描，不以本地模板证明真实部署 |
| 评测运行产物 | 临时输出不进入索引 |

`.docsconfig` 是隐藏配置文件；作为根配置入口保留，但不扩展为业务事实。

### 6.3 维护规则

- 目录、Skill、脚本契约、配置或实体层级变化后更新本指南。
- 四层指南各自维护结构、内容与完成锚点；根指南只维护跨层入口。
- 完成锚点只在正文与链接验证通过后写入。
- 扫描脚本候选数、Agent 实际阅读范围与未覆盖缺口须分别记录，不能互相替代。

<!-- sdx-indexing:indexing_finished_ms=1796702241446 -->
