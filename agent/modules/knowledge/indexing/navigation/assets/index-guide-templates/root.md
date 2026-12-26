# ai-knowledge INDEX-GUIDE

> **最后更新**: 2026-12-05
>
> **扫描**: `full` · `depth=2` · 仓库根单元；范围与边界见“索引边界”。
>
> **定位**: 元库目录驱动索引。先看顶层职责，再沿四层知识与 Agent 资源下钻。

## 一、概览与入口

### 1.1 速查表

| 需求 | 入口 | 职责 |
| --- | --- | --- |
| 项目说明 | [README.md](README.md) · [quick-start.md](quick-start.md) | 安装、接入与场景 |
| 协作契约 | [AGENTS.md](AGENTS.md) | 角色、读取顺序与写入边界 |
| 四层知识库 | [enterprise/INDEX-GUIDE.md](enterprise/INDEX-GUIDE.md) · [business/INDEX-GUIDE.md](business/INDEX-GUIDE.md) · [system/INDEX-GUIDE.md](system/INDEX-GUIDE.md) · [application/INDEX-GUIDE.md](application/INDEX-GUIDE.md) | 各层目录地图 |
| Agent 资源 | [agent/README.md](agent/README.md) · [Skill 清单](agent/skills/README.md) | 语义、协议、规则、技能与脚本 |
| 安装编排 | [bootstrap.sh](bootstrap.sh) | Agent 与知识库安装入口 |
| 未闭合事项 | [TODO-LIST.md](TODO-LIST.md) | 烤干待办 |

### 1.2 元信息

| 项 | 内容 |
| --- | --- |
| 项目 | `ai-knowledge` 元库 |
| 运行形态 | Markdown、YAML、Bash、Python |
| 配置 | `.docsconfig` |
| 当前范围 | 仓库根；隐藏目录排除 |
| 事实性质 | 四层包含 `EXAMPLE` 模板；示例不等于真实业务部署 |

## 二、目录结构

### 2.1 顶层职责

```text
./
├── README.md / AGENTS.md / quick-start.md / TODO-LIST.md
├── bootstrap.sh / .docsconfig
├── agent/
├── application/
├── system/
├── business/
└── enterprise/
```

| 顶层 | 职责 |
| --- | --- |
| `agent/` | 知识语义、布局、协议、规则、技能、共享脚本与测试 |
| `application/` | 应用层实现知识；DE、VO、DMS、AS、API、TBL、PDS、MW、CMP |
| `system/` | 系统层业务与产品知识；系统、应用、数据实体 |
| `business/` | 解决方案层产品与方案知识 |
| `enterprise/` | 公司层业务、领域架构与解决方案槽位 |
| 根文件 | 项目入口、协作契约、安装编排与待办 |

### 2.2 排除范围

隐藏目录、缓存、构建产物、生成目录、外部软链目标不纳入本轮目录事实。

## 三、四层知识库

| 层 | 本层首次定义 | 指南 |
| --- | --- | --- |
| 公司 | VC、VS、BD、BSD、EC、BU、BS、BI、TC | [enterprise](enterprise/INDEX-GUIDE.md) |
| 业务解决方案 | DC、SCN、BP、ACT、RR、BO、BR、BE、PL | [business](business/INDEX-GUIDE.md) |
| 系统 | BC、AGG、AB、EVT、PD、PM、FT、UC、SR、SYS、SC、APP、MS、AC、DD、DS、ENT | [system](system/INDEX-GUIDE.md) |
| 应用 | DE、VO、DMS、AS、API、TBL、PDS、MW、CMP | [application](application/INDEX-GUIDE.md) |

## 四、Agent 资源

| 目录 | 职责 |
| --- | --- |
| [agent/modules/knowledge/](agent/modules/knowledge/README.md) | 治理、实体关系、OKF 与联邦语义 |
| [agent/modules/core/writing/](agent/modules/core/writing/contracts/README.md) | 知识树、技能树、Markdown 与路径布局 |
| [agent/modules/core/collaboration/](agent/modules/core/collaboration/contracts/README.md) | 路由、澄清、烤干、质量与交付协议 |
| [agent/rules/](agent/modules/core/engineering/contracts/CONVENTIONS.md) | 通用与目标工程规则 |
| [agent/skills/](agent/skills/README.md) | Skill 工作流、门禁、脚本与测试 |
| [agent/README.md · 运行入口](agent/README.md#运行入口) | foundation、tooling 与回归入口 |

## 五、工具链与验证

| 工具 | 用途 |
| --- | --- |
| Bash 5+ / Git | 安装、配置、联邦与版本操作 |
| Python 3 | 索引、OKF、校验与辅助工具 |
| Perl | 路径改写 |
| 真实软链 | 联邦槽位与 Agent 安装树 |
| `rg` / `rsync` / `curl` | 检索、同步与网络获取 |

## 六、索引边界

### 6.1 覆盖范围

[未索引] 本轮目录扫描状态以实际 dry-run 结果为准。

### 6.2 排除列表

隐藏目录、缓存、构建产物、生成目录、外部软链目标不纳入。

### 6.3 维护规则

- 目录、Skill、脚本契约、配置或实体层级变化后更新本指南。
- 完成锚点只在正文与链接验证通过后写入。
- 子层指南各自维护结构、内容与锚点。

<!-- sdx-indexing:indexing_finished_ms=0 -->
