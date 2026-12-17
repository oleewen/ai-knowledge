# docs-indexing 质量验收

勾选壳；细则外链各 SSOT。正文完成后、更新完成锚点前检查；写后烤干见 [workflow.md](workflow.md)。

共享受众维 A/B/C/E：[modules/core/writing/contracts/audience.md](../../../modules/core/writing/contracts/audience.md)。

## 本技能受众差额

| 宜写 | 宜弱化 |
| --- | --- |
| 目录地图、职责、可达路径 | 长教程、整份命令手册、重复正文 |
| 已读范围与缺口原因 | 无证据的覆盖率或「全量完成」声明 |
| 本轮模式与基线解释 | 独立日志表和无关运行细节 |

锚点仅用于增量定位，不作审计日志；时间展示见 [parameters §2.0](parameters.md#20-对人展示时间锚agent-输出)。

## 内容与结构

- [ ] 已按当前知识库选择模板；章节与目录职责一致；无内容用 `[未索引]` 并说明原因 — [knowledge-layer-spec](knowledge-layer-spec.md)
- [ ] 事实、版本、接口与路径均有实际读取证据；无法核实的不写成结论
- [ ] 条目简短、可导航，优先表格；不把指南写成教程或命令手册
- [ ] 同一事实只在最合适章节定义，跨章用链接
- [ ] 路径展示与目标仓库约定一致；Markdown 链接从指南位置可解析
- [ ] 业务库指南链接与路径字面量只指向 `{DOC_DIR}/knowledge/**`；仓根指南按根模板进入四层 — [层根索引引用](../../../modules/knowledge/federation/contracts/federation.md#层根索引引用)

## 覆盖与增量

- [ ] 索引边界区分脚本候选统计与 Agent 实际阅读；列出未读/部分读取/排除及原因
- [ ] depth 3 已遍历确认范围，未用抽样代替精读 — [scan-spec](scan-spec.md)
- [ ] incremental 基线有效，四类 Git 变更已检查；重命名/删除已处理，未变章节仍在 — [parameters](parameters.md#2-增量基线)
- [ ] 收尾前复查扫描期间变化；源文件仍有未覆盖变化时保留旧完成锚点

## 写入边界

- [ ] frontmatter、OKF 与 docs-build 实体块保留；实体块失效引用单独报告
- [ ] 只写当前目标指南；无独立日志或未授权下游产物
- [ ] 预览及候选扫描不改文件；`--rewrite` 只改运行块
- [ ] 正文成功后才显式更新唯一正文锚点；代码围栏示例不算锚点 — [indexing-log-spec](indexing-log-spec.md)
- [ ] 写后完成共享受众质检与当前单元烤干，再等待用户动作
