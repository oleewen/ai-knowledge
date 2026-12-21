# 架构审计

架构维护者负责。仓库根执行 `bash agent/dev/architecture/run.sh [agent] [--baseline 审阅.json]`。
默认只读 agent 目录，不执行被审计代码。需 Python 3 和 PyYAML。
标准输出 JSON 的 findings 是全部违规。将审阅后的 findings 数组单独存放在扫描树外作为基线。
existing 与 new 按 rule、source、target 三项精确区分。无新增返回 0，有新增返回 1，参数或基线错误返回 2。
blind_spots 列出不支持的分析和跳过的文件，退出 0 仍需检查覆盖范围。重复基线 findings 返回 2；目录与文件软链不跟随，逐项记为 `directory_symlink`/`file_symlink`，未支持项列 `file_symlinks`。

标准规则遵循[依赖契约](../../modules/core/development/contracts/dependencies.md)。
仓内规则在 rules.py 的 REPOSITORY_RULES 注册，接收根路径、包列表和引用三元组（源路径、目标、所属包下标），只读共享数据，返回违规序列。
REPO-01 检查模块自依赖。旧 tooling/architecture.py 为集成测试兼容，仅返回十条标准规则的完整结果。
运行 `python3 -B agent/dev/architecture/tests/test_cli.py` 验证独立入口。
