# dev/migrations · 一次性仓库迁移（目标态）

> **定位**：仓库级一次性迁移的登记与历史样本；`registry.yaml` 登记计划中、可执行、已完成、历史归档、已停用状态。
> **边界**：默认停用；不在产品正常运行路径启用；产品可复用迁移能力归所属领域模块（如 Ontology schema 迁移归知识模型）。

## 文件级目标目录树

```text
agent/dev/migrations/
├── README.md          # 状态、执行与隔离规则
├── registry.yaml      # 迁移登记：id/status/scope/entry/evidence
├── <migration-id>/    # 说明/预览/执行/核验/恢复/历史样本/专项回归（默认停用）
└── ontology-v1/       # 既有 v1 历史夹具与参考（只读；不隐式消费）
```

## 执行与验收

- 每项迁移独立提供：说明、预览、执行、核验、恢复、历史样本与专项回归；默认停用，仅显式授权与执行。
- 人工参考样例与有效测试隔离；已归档/已停用迁移不得成为运行依赖；历史证据只读保留，不改写新年份样本。
- 验收：状态与入口一致；执行前预览/授权；失败可恢复；测试不把停用迁移当产品能力。

## 历史断言归属

迁移维护者负责 [登记表](registry.yaml)。planned 只记录计划，executable 仍需单独授权，completed 保留完成证据，archived 仅供查阅，disabled 禁止常规执行。登记本身不启动任务。

- [常规登记检查](../integration/test_migration_registry.py) 接管原技能切换测试的停用断言，按身份核对两项状态。Quick 和 Full 都通过 integration 发现一次。
- [专项回归](skill-cutover/rehearsal.py) 保留旧布局数量、预览、执行与核验、故障回退、过期授权、续跑、恢复七项，另测命令行审批。仅按[演练说明](skill-cutover/README.md)显式运行。
- cutover 01–11 和 task 系列保留在集成套件，按[场景](../testing/repository/scenarios.sh)检索。摘要、恢复及消费方测试读取 ontology-v1 静态样本，不运行归档迁移。
