# docs-upgrade 反模式

误用 → 正确落点。症状见 [gotchas.md](gotchas.md)。

| 误用 | 正确落点 |
| --- | --- |
| 用清空式 docs-install knowledge 重装「升级」 | 本技能；保正文。装机用 [docs-install](../../docs-install/SKILL.md) |
| 试图用 `--ref` 改变升级对照线 | 固定 main；用 `--version` 选择 main 发布版本 |
| 有 origin 却读本地 main 或 HEAD | fetch 后只用 `origin/main`；无 origin 才用本地 main |
| 认为元库脏就不能升级，或脏文件会进入模板 | 本技能忽略工作区状态，只读发布 commit |
| 未选版本直接按“最新元库”升级 | 先 `--list-versions`；默认推荐最高版本，等确认 |
| 把当前 version 当 HEAD；全仓新发布=全层文件都升级 | [版本与增量](workflow.md#全量与增量)：文件范围仅本层 |
| 增量缺 DESIGN.version 发布时偷偷转全量 | 增量硬停；由用户显式选择全量 |
| 同版本仍跑增量，或猜上一不同版本作差分 | [版本与增量](workflow.md#全量与增量)：同版本只准 `full` |
| 指定路径/文件升级，或传路径参数 | 已移除；只能按版本、全量/增量与批次升级 |
| 多内容批次不选批次直接 apply | 显式 `--batch`；根文件 `root`，目录 `dir:<顶层>` |
| 每批完成就推进版本 | 全部批次 + global + A/B 后才推进（upgrade-model §7） |
| scaffold 成功就宣称升级完成 | 结构重填、实体迁移、未落位与整单验收仍须完成 |
| 以为 scaffold 后不必再跑路径改写 / 应改 IDE 段 | consumer 重填后必须 `--rewrite-agent-paths`；`global` 全树幂等兜底；不改 IDE 段 |
| meta 内容批也提前改 `.agents/` 或调 `--rewrite-agent-paths` | meta 仅 `global` 做路径收尾；误调新 CLI 须硬错 |
| 以为备份只含实际改动 | 每批备份为安全超集 |
| 槽位真文件全部排除；changelogs 另有保留策略 | [分类与排除](merge-rules.md#3-清单桶脚本) |
| 任意同前缀目录都当真实例 | [实例判定](merge-rules.md#31-缺失示例与真实实例) |
| 已有真实体只跳过缺失样例，不迁移 Profile；或把样例正文、ID、关系、时间戳复制到真实体 | [实体样例对齐](merge-rules.md#32-实体样例对齐脚本映射) / [Profile 迁移](merge-rules.md#51-实体-profile-迁移agent) |
| 样例正文变化也触发全部真实体重写；已合规实体仍刷新 `timestamp` | [结构签名](merge-rules.md#32-实体样例对齐脚本映射)；只写结构差异 |
| 名称命中即改写；YAML 解析失败仍强修 | [阻断规则](merge-rules.md#32-实体样例对齐脚本映射)；阻断项保留原文 |
| 同级已有非样例目录就认为无需样例检查 | [匹配边界](merge-rules.md#32-实体样例对齐脚本映射)：目录样例按同父目录同 `TYPE` 递归到非样例目录，非合规进对齐，已合规单列不写 |
| 把 `实体样例已合规` 为空或 `实体样例对齐` 为空当成未映射 | 已合规只表示无需写；先确认同级非样例目录是否被递归扫描，非合规才应进入 `实体样例对齐` |
| 实体映射已命中，却仍复制同级 `*-EXAMPLE*` 骨架 | 缺失示例抑制复用实体映射；已命中真实体时样例进 `跳过`，不新增骨架 |
| 已有需求包，却只 scaffold 通用 `requirements/REQUIREMENT-EXAMPLE` | 优先按应用槽位 `REQUIREMENT-EXAMPLE` 生成需求包映射；通用示例进 `跳过`，真实包手工迁移后不自动写正文 |
| 需求包样例无 H2-H6 仍重写 PRD/ASD/TDD 正文 | [需求包 Profile 迁移](merge-rules.md#52-需求包-profile-迁移agent)；真实文档整文件胜出，仅迁移索引/包结构 |
| 为补齐样例在系统层自动创建 DSD/TDD 正文 | DSD 正文归应用库；只迁移已存在文档，不凭空造业务正文 |
| 未落位只需逐项；轻流程 `S` = 跳过全部未落位 | [未落位三档](gates.md#未落位策略) |
| 用本技能装 Agent / 追生态技能 / 登联邦 | [agent-install](../../agent-install/SKILL.md) / [skill-upgrade](../../skill-upgrade/SKILL.md) / [docs-link](../../docs-link/SKILL.md) |
| 根级 DESIGN 本地契约靠升级保留 | 根 DESIGN 整文件覆盖特例；须保留的模板契约先更新元库 |
