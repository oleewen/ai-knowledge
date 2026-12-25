# 仓库维护检查

仓库维护者在仓库根用 Bash 5 和 Python 3.10+ 执行。以下命令只读，结果输出到终端。非零时先核对环境和诊断，检查未执行不能算通过。

```bash
bash agent/dev/tooling/tools/validate-guide.sh --root . --output both --strict
bash agent/dev/architecture/run.sh
python3 agent/dev/tooling/sdd-closeout.py check --summary
python3 agent/dev/tooling/sdd-closeout.py check --require-complete --require-evidence
```

`.sdd` 功能收尾先跑 `sdd-closeout.py check --summary --feature NAME`，确认验收条件已全部勾销后用 `resolve FEATURE ISSUE` 标记 `resolved`；全部任务解决后执行 `archive FEATURE`，按整目录移入 `.sdd/archive/feature-NAME/` 并更新会话功能索引。仍存在未勾销验收项或未解决任务时，工具拒绝写入/归档并返回非零；归档门禁用 `static-check.sh` 与 `finishing-a-development-branch` 共同执行。

`check --summary` 输出每个 feature 的 issue 状态分布与验收条件进度；`check --require-complete` 只要存在 `ready-for-agent` 或 `claimed` issue 就失败，不能把部分完成报告为完成。`check --require-evidence` 要求所有 `claimed` issue 的 `## Comments` 已记录实现路径/改动和验证结果；认领说明和下一步计划不算验证证据。若本轮只是暂停而非完成，报告必须按“未完成交接”列出 frontier、未提交/未合并改动和续跑命令，不得宣称完成或执行清理。

[导航检查](tools/validate-guide.sh)将警告也视为失败。[独立架构审计](../architecture/run.sh)默认报告全部违规，按[基线说明](../architecture/README.md)区分存量与新增。无新增返回 0，新增返回 1，参数或基线错误返回 2。

以下两项还要求工作区配置中的 WORK_SPACE 与 .docsconfig 的 REPO_DIR 拼接后指向当前仓库。另名工作树可在临时 HOME 下配置 .agents/configs，将 WORK_SPACE 指向同名隔离副本的父目录。

```bash
bash agent/dev/tooling/tools/validate-link-reachable.sh
bash agent/dev/tooling/tools/forbidden-ref-outer.sh
```

## 旧命令消费者与替代入口

| 旧入口 | 消费者 | 新入口与责任方 |
| --- | --- | --- |
| [architecture.py](architecture.py) | [架构夹具](../integration/test_architecture.py)和[迁移夹具](../integration/test_migration_harness.py)导入 audit_graph | 架构维护者提供[独立审计](../architecture/run.sh)，JSON 报告与 Python 返回值不同，保留旧接口 |
| [引用扫描器](tools/forbidden_file_refs.py)、知识与本体校验 | 外层检查、安装和兼容测试 | 见[正式导出与回退](public-tools.md) |
| [联邦写入](tools/federation-write.py)与[链接维护](tools/federation-link/docs-link.sh) | 旧脚本调用方，联邦操作测试仍导入兼容包 | [联邦包](../../modules/knowledge/federation/manifest.yaml)的 write 和 link |
| [函数标签](tools/function_labels.py) | [标签兼容测试](../testing/knowledge-validation/test_function_labels.py) | [架构标签](../../modules/sdx/architecture/labels.py) |
| [升级兼容](tools/upgrade-compat.py) | [质量契约](../../modules/platform/validation/contracts/quality.md) | [升级包](../../modules/platform/distribution/upgrade/manifest.yaml)的 upgrade_compat |

兼容命令可能执行写入，不属于上面的只读检查。各包维护者在 2.0 评审前复核仓内引用和外部调用日志，外部使用情况待确认，暂不移除。截止版本、负责人、活跃消费者和调用日志核对结果尚待用户核定，[兼容期待核项](compatibility-window.yaml)以结构化字段记录，结论为 DEFER；不得据此推断日期或删除入口。
