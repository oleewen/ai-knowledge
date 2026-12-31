# 执行步骤

1. 只读预览：`python3 scripts/migrate.py preview --doc /path/to/repo-or-docs`。核对 `status`、`identity`（id/name/source）、`changes`、`preserved_config`、`metadata` 与 `verification`；兼容库返回 `compatible` 且 `writes: false`。
2. 按[门禁](gates.md)确认后执行：`python3 scripts/migrate.py apply --doc /path/to/repo-or-docs --approve <approval>`。计划或基线变化会拒绝并提示重新预览。
3. 复跑 `preview`，应为 `compatible`、无剩余写入；确认旧 `.docsconfig` 仅保留非 KB 配置，旧 `knowledge-links.yaml` 已移除，新 `knowledge.yaml` 身份与关系可读。
4. 失败或中断时先停止：`python3 scripts/migrate.py rollback --doc /path/to/repo-or-docs --approve <approval>`。查看回退报告中的 `restored`、`already`、`preserved_external` 与证据路径；外改文件不覆盖。

迁移只直接映射已知字段并做专用语义转换，不追版本；未知结构、模型版本或冲突停止。备份与批次记录位于仓库 Git 元数据目录，不污染工作树。
