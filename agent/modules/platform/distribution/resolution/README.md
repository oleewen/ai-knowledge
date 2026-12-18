# resolution · 依赖求解与精确锁（目标态）

> **定位**：多根需求统一求解，能力闭包合并直至稳定；运行与研发闭包分开；确定性传播、回溯、循环检测与拓扑排序；生成每环境独立 `manifest.lock`。`model/ selection/ constraints/ graph/ solver/ strategies/ conflicts/ locking/ profiles/ interfaces/ tests/`。
> **边界**：核心只消费 Catalog 候选快照，按需调用 Catalog；不写入安装目标。

## 文件级目标目录树

```text
agent/modules/platform/distribution/resolution/
├── README.md        # 边界、目录树、公开接口与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── model/           # 根需求、能力、选择、图、锁与策略模型
├── selection/       # 根包与能力选择（预置 minimal/engineering/knowledge/ontology/sdx/development/full 及自定义）
├── constraints/     # 版本区间、契约、平台、制品、固定/排除、降级显式允许
├── graph/           # 运行/研发闭包含并、派生消费者与影响
├── solver/          # 确定性传播、回溯、循环检测、拓扑排序
├── strategies/      # fresh/frozen/incremental/selective/complete
├── conflicts/       # 无解/来源不足/求解未完区分与冲突链解释
├── locking/         # manifest.lock 生成/校验/指纹（排除机器路径/时间/指纹自身）
├── profiles/        # 求解 Profile
├── interfaces/      # 公开求解/图/影响/锁/差异接口
└── tests/           # 多根、回溯、环、选择性升级、失配、确定性、指纹稳定
```

## 精确锁与策略

- `manifest.lock` 记录根需求、环境条件、策略、快照、精确版本、能力、来源、依赖、契约与制品摘要；稳定指纹排除机器路径、时间与指纹自身。
- 策略：fresh 优先最新兼容正式版；frozen 失配即停；incremental 保持既有版本；selective 从目标起最小解锁；complete 全量重评。额外变更先确认，降级显式允许，孤立依赖单列。
- 同环境每包只激活一个版本；研发资源与所属包同版本；求解结果必须可复现、冲突可解释。

## 依赖与验收

- 依赖 Development Packaging 契约与 `catalog`（按需）；不依赖 Installation/Upgrade/Publishing/Skill/`dev/`。
- 验收：多根需求统一求解、循环检测与回溯、版本约束、选择性升级保持无关版本、精确锁失配阻断、无解/来源不足/未完成区分；可点击链接仅指向现存文件。

## 公开输入输出

- 输入：根需求（包/能力/Profile）、候选快照、环境条件/策略（fresh/frozen/incremental/selective/complete）、固定/排除/降级约束与当前锁。
- 输出：统一选择图、运行/研发闭包、拓扑序、精确 `manifest.lock`（根需求/环境/策略/快照/精确版本/能力/来源/依赖/契约/制品摘要）、稳定指纹、消费者影响与冲突/无解/来源不足/未完成诊断；失配即停，不写入目标。
