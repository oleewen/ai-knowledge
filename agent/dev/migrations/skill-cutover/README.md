# skill-cutover · 技能入口切换迁移（默认停用）

> **定位**：仓库级一次性迁移，把旧 26 个技能入口布局切到目标 34 个入口组合。
> **边界**：默认停用，不在产品正常运行路径启用；仅在匿名夹具上演练，不触碰真实 `$HOME/.agents`。

## 文件

```text
skill-cutover/
├── README.md            # 本说明
├── migrate.py           # 预览 / 执行 / 核验 / 恢复
└── fixtures/
    └── old-layout.json  # 26 旧名到 34 新名的匿名映射夹具
```

## 状态

注册于 [registry.yaml](../registry.yaml)，`status: disabled`。

## 使用

```bash
python3 agent/dev/migrations/skill-cutover/migrate.py preview  --root <匿名夹具根>
python3 agent/dev/migrations/skill-cutover/migrate.py execute  --root <匿名夹具根> --approved <摘要>
python3 agent/dev/migrations/skill-cutover/migrate.py verify   --root <匿名夹具根>
python3 agent/dev/migrations/skill-cutover/migrate.py restore  --root <匿名夹具根> --backup <事务目录>
```

- 预览零写入；执行前比对审批摘要（绑定写前快照），不匹配即拒绝。
- 任一步失败整批回退到写前状态；`--checkpoint` 续跑完成后不重复写入。
- 核验项：目标 34 入口齐全、18 个退役旧名不在运行目录与锁中、归属记录与目标一致、用户 `.docsconfig` 保留、发现入口锁摘要一致。

## 验收

专项回归见 `agent/dev/integration/test_migration_skill_cutover.py`（8 项）。运行证据见 `.sdd/feature-migrate-release/evidence/02/`。
