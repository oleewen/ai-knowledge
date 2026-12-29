# dev/testing · 确定性测试与发行门禁

> **定位**：仓库测试运行器、套件发现、环境选择、断言、夹具和报告。`agent/dev/testing/run.sh` 为聚合入口。
> **边界**：不承载正式产品实现。路由样本契约检查由 evaluation 入口提供，并纳入 Full。

## 发行检查

源码安装与组合发行在写入前核对同轮、同输入的 Full 与 Integration 报告。缺证据时补跑，失败、混轮或全部跳过均阻断。发行还须核对架构、隔离安装与组合验收，逐项验证每个根包确实被使用。每项缺失或失败均阻断发行。模型评测报告不参与放行。高风险 Skill 的验收清单存在性由 Full 检查，人工验收结果记录在现有变更记录中。

包自身通过 manifest 的 tests 声明确定性套件。运行器支持 `--quick`、`--full`、`--suite`、`--release` 和 `--results-dir`。运行报告说明实际执行的检查及失败原因。

本地需要执行完整门禁时显式运行 `bash agent/dev/testing/local-gate.sh`；它先执行静态检查，再运行受影响常规套件，涉及架构、集成、安装入口或配置时补跑完整 integration。`pre-commit` 不隐式调用 `local-gate.sh`，只保留轻量提交钩子，避免把完整测试门禁塞进每次提交。静态检查独立于本地任务跟踪格式。CI 中 Full 与 Integration 分开执行，但最终必须同时为 `exit-code 0`。
