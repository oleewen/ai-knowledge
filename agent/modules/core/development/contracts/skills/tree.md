# 技能包目录结构（SSOT）

> **定位**：`agent/skills/<skill-name>/` 的规范目标布局与职责边界。所有仓内技能统一遵循。
> **非目标**：不规定 `SKILL.md` 正文骨架（见 [skill-md.md](skill-md.md)）；不替代 [skills/routing.md](../../../../../skills/routing.md)。

**最后更新**: 2026-12-27

---

## 总览

```text
agent/skills/<skill-name>/
├── SKILL.md                 # 必选：入口
├── manifest.yaml            # 必选：身份、发行版本、依赖、导出与分发范围
├── LICENSE                  # 可选：按许可要求保留并随包分发
├── agents/                  # 必选
│   ├── openai.yaml          # 必选：平台元数据
│   ├── grader.md            # 可选：历史开发辅助材料
│   └── analyzer.md          # 可选：失败分析角色
├── references/              # 必选：渐进披露 SSOT
│   ├── workflow.md          # 必选
│   ├── gates.md             # 必选
│   ├── gotchas.md           # 必选
│   └── …                    # 可选：按职责增加专题文件或子目录
├── evals/                   # 源码必选 routing.json，运行包排除
├── scripts/                 # 可选：仅技能运行时辅助脚本
├── tests/                   # 可选：支撑 evals 的夹具/驱动/断言
└── assets/                  # 可选：生成用模板与样例
```

禁止其它顶层名（含缓存目录）。运行产物一律写到仓根 `.output/<skill-name>/`，不进技能树。

---

## 顶层职责

| 路径 | 必选 | 职责 | 边界 |
| --- | --- | --- | --- |
| `SKILL.md` | 是 | 触发、边界、最短路径指针 | 不复述 `workflow` 长步骤；不塞排障/判分 |
| `manifest.yaml` | 是 | 包身份、依赖与分发 | 运行必需文件须纳入 include |
| `LICENSE` | 按许可 | 许可与来源要求 | 存在时纳入 include |
| `agents/` | 是 | 平台元数据 + 评测角色提示 | 不放业务规格正文 |
| `references/` | 是 | 技能内渐进披露 SSOT | 不放可执行脚本、不放评测用例 JSON |
| `evals/` | 路由样本必需 | 路由契约样本；旧行为用例迁移完成前保留 | 禁止 `results*`、报告等运行产物 |
| `scripts/` | 否 | **运行时**被 workflow 调用的辅助脚本 | 不放仅评测用的 runner；共享库可放 `scripts/lib/` |
| `tests/` | 否 | 确定性回归与高风险行为验收清单 | 人工验收不构成发行报告 |
| `assets/` | 否 | 生成用模板 / 样例 | 模板 `*-template.md`；样例进 `assets/samples/` |

### 运行时与评测关系

源码检查要求 `evals/routing.json`。隔离安装后显式检查运行包，排除 `evals/`、`tests/`，保留必需入口、平台元数据、参考文件和声明的运行资源。运行文档的本地链接只指向随包文件或直接依赖的公开导出。源码专用位置用行内代码注明。

```text
运行时：SKILL → references/workflow → scripts/（仅执行期工具）
评测时：evals/evals.json → tests/（夹具·驱动·支撑断言）→ 需要时调用 scripts/
         └→ agents/grader.md 判分
产物：→ 仓根/.output/<skill-name>/…（不进技能树）
```

---

## `agents/` 文件

| 文件 | 必选 | 职责 |
| --- | --- | --- |
| `openai.yaml` | 是 | 平台/目录元数据 |
| `grader.md` | 否 | 历史开发辅助说明；不参与运行或发行放行 |
| `analyzer.md` | 否 | 评测失败归因；不改写 grader 判分表 |

---

## `references/` 文件

### 必选

| 文件 | 职责 | 禁止写入 |
| --- | --- | --- |
| `workflow.md` | 主线步骤、参数表、脚本 invocation、当前单元切分 | 长篇 binding 停点、排障表、判分规则 |
| `gates.md` | 写前/写后停点、授权、失败边界、与共享协议绑定 | 逐步操作手册、症状排障、评测跑法 |
| `gotchas.md` | 症状 → 检查与处置 | 分流哲学、协议条文复述、无症状的纯说教 |

### 可选

| 文件 | 何时建 | 职责 | 边界 |
| --- | --- | --- | --- |
| `README.md` | 除索引外递归计数 ≥4 份参考文档时必建 | 统一链接全部参考文档并说明何时读 | 无细则正文 |
| `anti-patterns.md` | 稳定「误用选型/概念」≥3 条 | 误用 → 正确落点 | 不写症状表；不复述 gates 条文 |
| `core-concepts.md` | 技能自有术语/对象模型 | 概念 SSOT | 不写步骤/闸门 |
| `parameters.md` | 参数表撑破 workflow | CLI/会话参数 SSOT | workflow 只留短表或链接 |
| `*-spec.md` / `algorithm.md` 等 | 领域重规格 | 单一规格主题 | 一文件一主题；不塞流程 |
| `quality-checklist.md` | 交付前需勾选壳 | 勾选项 + 外链至 gates/concepts/spec | 不复制长规则正文 |

### 禁止在技能 `references/` 留副本

| 现名 | 处置 |
| --- | --- |
| `modules/core/writing/contracts/audience.md` | 只链 [modules/core/writing/contracts/audience.md](../../../writing/contracts/audience.md) |
| `design-principles.md` | 并入 `core-concepts.md` 短节，或删并链共享原则 |

`gotchas` 与 `anti-patterns` 分工：前者处理**已出现症状**；后者处理**误用选型与概念模型**（可不建）。「不要跳过某 gate」类条文只属于 `gates.md`。

---

## `evals/` 与 `.output/`

**可保留**：`evals.json`、`eval-metadata-template.json`、触发/夹具规格（如 `TRIGGER-EVAL.md`、`trigger-eval.json`、`behavior-cases.json`、`fixtures.json`、`grader-calibration.json`）。

**禁止提交到技能树**（写入 `.output/<skill-name>/`）：

- `results*.json`、`*-results.json`、`*grading-results.json`
- `evaluation-report.md`、`maintenance-results.md`、以及同质验收报告

---

## 嵌套约定

| 目录 | 约定 |
| --- | --- |
| `references/<主题>/` | 同主题材料可成组，例如 `contracts/`、`tospec/`。统一由 `references/README.md` 导航，无需子索引 |
| `scripts/lib/` | 技能内共享运行库，公开接口由清单导出 |
| `tests/ACCEPTANCE.md` | 高风险技能的真实任务行为验收清单 |
| `tests/cases/`、`tests/fixtures/` | 用例脚本 / 夹具；聚合入口为仓根 `agent/dev/testing/run.sh --suite <skill>`（兼容 `agent/dev/testing/run.sh`），技能内不设 `tests/run.sh` |
| `assets/` | `*-template.md`（±json）；可读样例放 `assets/samples/` |
