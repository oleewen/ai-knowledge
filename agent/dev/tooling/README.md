# dev/tooling · 仓库审计与维护工具（目标态）

> **定位**：审计导入、声明、循环、边界、公开资源、职责归属与研发依赖，报告未覆盖范围；包含 architecture、manifests、references、inventory、generation、release、maintenance、tests。
> **边界**：只读审计（不修改目标）；正式领域实现（知识校验、联邦写入、实体转换等）归还领域包，tools 只保留薄入口/编排适配。

## 文件级目标目录树

```text
agent/dev/tooling/
├── README.md          # 工具清单、只读原则与验收
├── architecture/      # 依赖/边界/环/导出审计（architecture.py）
├── manifests/         # 清单/版本/身份核对
├── references/        # 路径引用与链接可达性
├── inventory/         # 包/技能/资源清点
├── generation/        # 受控生成编排（仅薄适配）
├── release/           # 发行辅助与发布计划核对
├── maintenance/       # 仓库维护只读检查
├── tests/             # 工具自身确定性回归
└── tools/             # 兼容薄入口（指向领域公开实现）
```

## 原则与验收

- 审计依据 Development Packaging/Modules/Skills 规范，报告规则、source、target 与未覆盖范围；不按迁移基线静默删减违规。
- 工具只读；写操作必须由领域公开 API 与授权执行；`tools/` 下的兼容入口不得内嵌领域实现或反向导入私有模块。
- 验收：ARCH 规则正反夹具、路径/链接/引用校验通过；工具自身测试纳入聚合；未执行范围明确报告。
