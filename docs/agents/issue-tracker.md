# Issue tracker: Local Markdown

项目使用 `.sdd/` 管理功能规格与实施任务。

## 存储约定

- 每个功能独立目录 `.sdd/<feature>/`。
- 功能名称使用 kebab-case。
- 功能规格使用 `spec.md`。
- 实施任务使用 `issues/NN-<slug>.md`，从 01 开始编号。
- 每个任务独立成文。
- 使用 `Status:` 记录任务状态。
- 使用 `Blocked by:` 声明前置任务。
- 讨论及处理记录追加至 `## Comments`。

## 发布与读取

技能要求发布 Issue 时，写入对应功能目录。
技能要求读取 Issue 时，按照功能和任务编号定位。

## Wayfinding

- `map.md` 维护探索目标、已确认决策及待解决问题。
- 使用 `Type:` 表达 research、prototype、grilling、task。
- 使用 claimed 和 resolved 表达认领及解决状态。
- 前置任务全部解决后，按编号选择可执行任务。
- 解决后记录答案，并同步更新探索地图。

## 跨框架工作区

Superpowers、OpenSpec、Spec Kit 和其他 SDD 技能共用工程根 `.sdd/<feature>/`。开始前先定位已有功能并读规格与任务状态。切换工具时复用功能名，禁止按框架重复建需求。新增材料采用以下约定。

| 材料 | 功能目录内的位置 |
| --- | --- |
| 共同入口 | `spec.md`、`plan.md`、`issues/`，探索按需使用 `map.md` |
| 执行证据 | `evidence/`，保留日志、快照、评审与恢复材料 |
| Superpowers | 规格、计划和任务直接使用共同入口，工具专属过程材料放 `superpowers/` |
| OpenSpec | `openspec/` 保留 proposal、design、tasks、specs 和变更归档的原生关系 |
| Spec Kit | `speckit/` 保留 research、data-model、contracts、checklists 等专属材料 |
| 其他框架 | `<framework>/` 保留工具要求的相对结构 |
| 历史快照 | `archive/` 按来源保留原件。校验清单与工作副本分离 |

写入时优先传入显式目标。工具固定输出相对目录时，在功能目录内准备隔离工作区，先确认工具解析的实际根和输出目标。若工具回溯到 Git 根或要求固定仓库布局，先在独立工作区生成并核对后导入，不直接在仓库根初始化另一套材料。需要修改产品源码时仍以实际工程为准。保留原生文件时，共同入口只维护导航、任务状态及必要差异，状态冲突先核实。

新产物不写旧会话目录。旧路径只供历史调用兼容。归档前后核对数量与摘要，重名不同内容时停止覆盖。原始补丁、测试结论和时间戳不随工作副本更新。会话目录外只引用路径模式，正式文档和仓库待办仍按工程契约维护。

## 执行与续跑

派发前用 `bash agent/dev/tooling/task-brief.sh <feature> <任务编号>` 读取正式任务文件及其状态。由需求决定执行位置。用户已指定原工作区时，在该位置执行并在任务评论记录实际路径。历史框架计划仅供追溯。

回归时向 `agent/dev/testing/run.sh` 传入 `--results-dir`，目标为本功能 evidence 下尚不存在的目录。从 results.tsv 读取已结束套件及退出码，从 exit-code 读取整轮结果。缺整轮结果时保留原证据，只用 `--suite NAME` 补跑缺少记录的套件，结果另存。
