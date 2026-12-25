# SDD 会话约定（Agent SSOT）

> Superpowers、OpenSpec、Spec Kit 及其他规格驱动流程共用工程根 `.sdd/`。会话材料不替代正式知识或用户确认。推进规则见[共享门禁](../gates.md)。

## 统一落点

从当前检出的工程根解析，独立工作树各用自己的根。非 Git 工程根不明确时先确认。功能名用 kebab-case，功能目录固定 `feature-<feature>` 前缀，跨框架协作沿用同一功能名。写入前核对实际路径，禁止经软链越出目标工程。

| 材料 | 工程根相对落点 | 用途 |
| --- | --- | --- |
| 规格 | `.sdd/feature-<feature>/spec.md` | 统一需求与验收入口 |
| 计划与探索 | `.sdd/feature-<feature>/plan.md`、`.sdd/feature-<feature>/map.md` | 执行顺序、探索与决策 |
| 任务 | `.sdd/feature-<feature>/issues/NN-<slug>.md` | 每项独立编号和状态 |
| 证据 | `.sdd/feature-<feature>/evidence/` | 日志、快照、补丁和复验结果 |
| 框架材料 | `.sdd/feature-<feature>/<framework>/` | 工具专属格式及其原生工作区 |
| 归档 | `.sdd/archive/feature-<feature>/` | 被取代或完成的 feature 整目录归档 |

共同入口（`spec.md`、`plan.md`、`issues/`，`map.md` 按需）全局强制；框架专属子目录 `<framework>/` 由仓库按所选框架自定义，布局随该框架原生结构。跨框架交接使用统一规格、计划和任务入口，工具特有材料由入口相对链接，避免重复维护。

本仓默认忽略本地会话材料，不变更全局配置。知识入口、正文链接与联邦范围扫描排除整个会话区，包含显式指定的子目录与软链别名。历史目录仅用于兼容读取。

## 存储约定

- 每个功能独立目录 `.sdd/feature-<feature>/`。
- 功能名称使用 kebab-case。
- 功能规格使用 `spec.md`。
- 实施任务使用 `issues/NN-<slug>.md`，从 01 开始编号。
- 每个任务独立成文。
- 使用 `Status:` 记录任务状态，允许 `ready-for-agent`、`claimed`、`resolved`。
- 使用 `Blocked by:` 声明前置任务。
- 每个任务以 `- [ ]` / `- [x]` 列出验收条件；标记 `resolved` 前必须逐项核实并全部改为 `- [x]`，不得留空、伪造或只写结论不勾销。
- 讨论及处理记录追加至 `## Comments`。任务处于 `claimed` 时，Comments 必须包含实际实现位置/改动（文件名、路径或 diff）与验证结果（命令、测试结果或退出码）；仅写“已认领/下一步测试”不算完成证据。

## 发布与读取

技能要求发布 Issue 时，写入对应功能目录。
技能要求读取 Issue 时，按照功能和任务编号定位。

## Wayfinding

- `map.md` 维护探索目标、已确认决策及待解决问题。
- 使用 `Type:` 表达 research、prototype、grilling、task。
- 使用 claimed 和 resolved 表达认领及解决状态。
- 前置任务全部解决后，按编号选择可执行任务。
- 解决后记录答案，并同步更新探索地图。

## 从设计讨论交接到规格

在同一功能会话内，先核对现有规格、任务和决策记录（如 `map.md`）。沿用仍有效的已确认结论，只补问影响当前规格的未决事项、冲突或因前提变化而需要复核的决策。

- 决策记录保留结论、依据、依赖和替代关系。完整设计与关键取舍可作为设计附录，已有设计材料直接引用，避免复制正文。
- `spec.md` 将已确认结论转为用户故事、需求和可验证的验收条件，用决策编号或相对链接追溯依据。未决事项单列，不写成已确认需求。
- 进入计划和任务阶段后，`plan.md` 说明实施策略与依赖顺序，`issues/` 中的任务引用对应需求与验收条件。决策修订时仅复核受影响的规格、计划、任务和链接，保留任务编号及处理记录。

交接不扩大授权范围。仅获准生成规格时，止于规格，后续阶段按共享门禁推进。

## 跨框架工作区

Superpowers、OpenSpec、Spec Kit 和其他 SDD 技能共用工程根 `.sdd/feature-<feature>/`。开始前先定位已有功能并读规格与任务状态。切换工具时复用功能名，禁止按框架重复建需求。共同入口全局固定，框架专属材料按仓库所选框架自定义。

| 材料 | 功能目录内的位置 |
| --- | --- |
| 共同入口 | `spec.md`、`plan.md`、`issues/`，探索按需使用 `map.md` |
| 执行证据 | `evidence/`，保留日志、快照、评审与恢复材料 |
| 框架专属 | `<framework>/` 保留工具要求的相对结构（如 `superpowers/`、`openspec/`、`speckit/`） |

写入时优先传入显式目标。工具固定输出相对目录时，在功能目录内准备隔离工作区，先确认工具解析的实际根和输出目标。若工具回溯到 Git 根或要求固定仓库布局，先在独立工作区生成并核对后导入，不直接在仓库根初始化另一套材料。需要修改产品源码时仍以实际工程为准。保留原生文件时，共同入口只维护导航、任务状态及必要差异，状态冲突先核实。

新产物不写旧会话目录。旧路径只供历史调用兼容。会话目录外只引用路径模式，正式文档和仓库待办仍按工程契约维护。

## 归档

被取代或完成的功能整目录移入 `.sdd/archive/feature-<feature>/`，目录结构与活跃 feature 保持一致；归档前所有 task 必须为 `resolved` 且全部验收条件已勾为 `- [x]`。归档前后核对数量与摘要，重名不同内容时停止覆盖，重复执行同内容归档必须幂等。历史追溯交给 Git，不在 `.sdd/` 内另建 sha256 校验清单。原始补丁、测试结论和时间戳不随工作副本更新。

功能收尾使用可执行工具，不靠口头检查：

```bash
python3 agent/dev/tooling/sdd-closeout.py check [--feature NAME] [--summary] [--require-complete] [--require-evidence]
python3 agent/dev/tooling/sdd-closeout.py resolve FEATURE ISSUE
python3 agent/dev/tooling/sdd-closeout.py archive FEATURE [--summary TEXT]
```

`check --summary` 输出每个 feature 的 issue 状态分布与验收进度；普通 `check` 校验状态与归档不变量，`check --require-complete` 在仍有 `ready-for-agent`/`claimed` issue 时失败，收尾和交付报告必须使用该模式（或明确标注“未完成交接”，不得宣称完成）。`check --require-evidence` 要求所有 `claimed` 任务的 `## Comments` 有实际实现位置/改动和验证结果；只有认领说明或下一步计划时失败。`resolve` 只负责在验收条件已全部勾销后把 `Status` 改为 `resolved`；`archive` 在仍有未解决任务时非零退出且保持目录不动。移除 worktree 或分支前必须执行 `archive`（已归档时幂等通过），并在 `finishing-a-development-branch` 的 Step 6 之前停下修复，不得跳过。`static-check.sh` 对现有 `.sdd` 运行 `check`，已 `resolved` 但仍有 `- [ ]` 的任务会阻断提交。

## 引用隔离

- 目录外不得引用 `.sdd/`、`.superpowers/` 下的任何具体文件，包括无日期、无扩展名、日志、JSON 和 diff；隐藏或被 Git 忽略的外部正文同样适用。
- 目录内部可互引；目录契约、占位模式与通用正则可写入规则说明。测试路径在隔离夹具中构造，不能以无日期文件名绕过检查。
- 知识库已有会话稿引用时，先把必要结论整理至正式知识来源；已有正式来源则改引，再移除会话稿引用。未经核实的结论仍标为待确认。
- 内部引用豁免不代表历史目录仍是合法的新产物落点。验收入口及规则见 [CONVENTIONS.md](../../../engineering/contracts/CONVENTIONS.md#superpowers-ref-isolation)。

## 迁移

1. 清点当前工程的既有规格、计划及证据，核对目标重名、软链、Git 跟踪状态和工具路径身份；其他 checkout 单独处理。
2. 获得迁移授权后，按功能整目录归档到 `.sdd/archive/feature-<feature>/`。目标存在时先比对内容，冲突不得覆盖。
3. 更新工作副本的相对链接和任务入口，归档不改写。历史哈希、时间和测试结果保留，不能重算后冒充当时验证；改写后的历史 diff 不作为原始补丁直接重放。
4. 同步路径契约、引用隔离、索引排除和行为测试；验证文件完整性、引用可达性及仓库忽略范围。全局配置变更须获得用户明确授权。

## 执行与续跑

派发前用 `bash agent/dev/tooling/task-brief.sh <feature> <任务编号>` 读取正式任务文件及其状态。由需求决定执行位置。用户已指定原工作区时，在该位置执行并在任务评论记录实际路径。历史框架计划仅供追溯。

任务完成仅表示该任务已在实施工作区通过验收。依赖上游成果时，先核实当前工作区中所需产物是否存在并满足交接条件。不能仅凭任务状态认定成果已集成或可用。

回归时向 `agent/dev/testing/run.sh` 传入 `--results-dir`，目标为本功能 evidence 下尚不存在的目录。从 results.tsv 读取已结束套件及退出码，从 exit-code 读取整轮结果。缺整轮结果时保留原证据，只用 `--suite NAME` 补跑缺少记录的套件，结果另存。

## 与正式规约区分

| 类型 | 路径模式 | 职责 |
| --- | --- | --- |
| 会话规格、计划、证据 | 工程根 `.sdd/feature-<feature>/` | 本地协作材料，非正式 SSOT |
| 功能规约 FSD | `{DOC_DIR}/requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/fsds/FSD-*.md` | 正式功能规约；[应用侧只读消费](../../../../sdx/architecture/contracts/central-spec.md) |

不得将普通 `fsds/`、`plans/` 或 requirements 中的规约目录作为会话材料批量迁移；禁止引用 `ideas/**` 的既有约束继续适用。
