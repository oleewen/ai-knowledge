# upgrade · 升级、迁移与恢复（目标态）

> **定位**：兼容评估、迁移路径、检查点与恢复；覆盖 Agent、知识库、第三方技能三类 Profile。`model/ assessment/ comparison/ compatibility/ impact/ paths/ migrations/ planning/ execution/ recovery/ profiles/{agent,knowledge,external-skills}/ interfaces/ tests/`。
> **边界**：复用 Resolution 分析消费者、Installation 事务；领域提供迁移与兼容判断；外部委托失败停写并保留现场，不自动重试、换源或回滚。

## 升级工具公开入口

旧知识库升级仅支持只读预览和诊断。执行与验收请使用 `kb-upgrade` 重新预览并核准。

发行升级维护者负责 [工具导出](manifest.yaml)。知识库使用者可在目标工程执行 [docs_upgrade](cli/docs-upgrade.sh) 的 `--dry-run`，或用 [upgrade_compat](upgrade-compat.py) 的 `--doc PATH` 读取兼容结论。诊断模式退出 0 仍须核对 `can_advance_version`。缺少校验导出时退出 2。

包切换调用方加载 [package_switch](cli/lib/apply.sh) 后执行 `apply_package_switch TARGET PLAN`。失败返回非零。若写后摘要变化，保留外部内容，在标准错误列出冲突和备份目录，人工核对后再重试。

旧升级命令与发布检查脚本可切回原路径，转发到同一份实现。兼容期至 2.0 评审，退役前核对调用日志。回退版本时同时恢复匹配的领域包与转发器。

## 文件级目标目录树

```text
agent/modules/platform/distribution/upgrade/
├── README.md        # 边界、目录树、公开接口与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── model/           # 升级对象/检查点/路径/迁移模型
├── assessment/      # 兼容评估与风险
├── comparison/      # 版本/声明/能力/契约/制品/资源对比
├── compatibility/   # 直接兼容/需迁移/不兼容/待核实 分开判断
├── impact/          # 复用 Resolution 的消费者影响
├── paths/           # 优先直达；按领域声明分步路径
├── migrations/      # 领域迁移契约（数据转换归领域）
├── planning/        # 不可变升级计划
├── execution/       # 分批执行、检查点、引用 Installation 事务
├── recovery/        # 恢复与显式回滚（不可逆须备份与专项授权）
├── profiles/        # agent / knowledge / external-skills
├── interfaces/      # 公开 API
└── tests/           # 兼容评估、选择性升级、三方比较、外部失败停写、恢复
```

## 升级语义

- 分开判断风险与直接兼容、需要迁移、不兼容、待核实；优先直达，按领域声明选择分步路径；区分升级、降级与回滚。
- Agent 升级保持无关版本，已选研发资源同步升级；知识库按 main 发布快照独立选版，全量对齐或基于可信版本增量升级（同版仅全量），根文件/顶层目录分批/领域迁移/全局收尾分别验收，保护正文与联邦身份，纯结构变更须差异证明，事实/关系变化交领域裁决，全部必要条件通过后才推进版本。
- 第三方 Skill 按来源/链接/锁识别归属，补源与安装分别授权；旧上游/本地/新上游三方比较，合并只作候选；委托工具不得扩大范围，失败停写、不自动重试/换源/回滚；核对输出/实际内容/锁并留存恢复材料与逐项状态。
- 不可逆迁移须备份、可验证恢复方案与专项授权；复用 Resolution 分析消费者，引用 Installation 事务与检查点。

## 依赖与验收

- 依赖 Packaging、Foundation、Resolution、Installation；不依赖 Publishing/Bootstrap/Skill/`dev/`。
- 验收：兼容判断分类、直接/分步路径、选择性升级保留无关版本、领域迁移与数据保留、分期验收检查点、第三方委托失败停写与现场保留、恢复/回滚与不可逆授权。

## 公开输入输出

- 输入：已安装组合与精确锁、目标版本/发布快照、领域迁移与兼容契约、策略/Profile（agent/knowledge/external-skills）、检查点与恢复材料。
- 输出：风险与兼容分类（直接兼容/需迁移/不兼容/待核实）、消费者影响、迁移路径与检查点计划、分批执行结果、恢复/回滚结果与逐项状态；第三方外部委托失败停写并保留现场，报告不可自动重试/换源/回滚。
