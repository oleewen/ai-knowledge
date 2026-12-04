# docs-upgrade 反模式

误用 → 正确落点。症状见 [gotchas.md](gotchas.md)。

| 误用 | 正确落点 |
| --- | --- |
| 用清空式 docs-install knowledge 重装「升级」 | 本技能；保正文。装机用 [docs-install](../../docs-install/SKILL.md) |
| 未传 `--ref` 当成对齐 main；或以为传了 ref 可忽略脏工作区 | [源解析](workflow.md#源解析) |
| 当前 version 等于 HEAD；全仓新发布=全层文件都升级 | [版本范围](workflow.md#版本范围与推进)：文件范围仅本层 |
| scaffold 成功或指定对齐 DESIGN 就推进整库 version | 须兼容门禁 + 整单条件；指定模式不推进整库版本 |
| 以为重填后一定已重写 Agent 路径 / 应改 IDE 段 | [路径收尾](workflow.md#整树执行) |
| 以为备份只含实际改动；或指定模式也有 scaffold 备份 | 整树备份为安全超集；指定模式不强制 `.docs-init` |
| 槽位真文件全部排除；changelogs 另有保留策略 | [分类与排除](merge-rules.md#3-清单桶脚本) |
| 任意同前缀目录都当真实例；指定模式也跳示例 | [实例判定](merge-rules.md#31-整树缺失示例与真实实例) |
| 已有真实体只跳过缺失样例，不迁移 Profile；或把样例正文、ID、关系、时间戳复制到真实体 | [实体样例对齐](merge-rules.md#32-实体样例对齐脚本映射) / [Profile 迁移](merge-rules.md#51-实体-profile-迁移agent) |
| 样例正文变化也触发全部真实体重写；已合规实体仍刷新 `timestamp` | [结构签名](merge-rules.md#32-实体样例对齐脚本映射)；只写结构差异 |
| 名称命中即改写；YAML 解析失败仍强修 | [阻断规则](merge-rules.md#32-实体样例对齐脚本映射)；阻断项保留原文 |
| 指定目录只扫本库；附件必须 `@`；脚本可传 `--path` | [路径展开](parameters.md#指定路径展开)；Agent 编排，无脚本 `--path` |
| 未落位只需逐项；轻流程 `S` = 跳过全部未落位 | [未落位三档](gates.md#未落位策略) |
| 用本技能装 Agent / 追生态技能 / 登联邦 | [agent-install](../../agent-install/SKILL.md) / [skill-upgrade](../../skill-upgrade/SKILL.md) / [docs-link](../../docs-link/SKILL.md) |
| 根级 DESIGN 本地契约靠升级保留 | 根 DESIGN 整文件覆盖特例；须保留的模板契约先更新元库 |
