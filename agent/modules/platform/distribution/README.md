# Distribution 分发组（6 包，目标态）

> **定位**：包分发生命周期：来源与候选、求解与精确锁、安装与恢复、升级、发布、引导。本页仅维护导航、生命周期、职责与依赖矩阵；六个子包各自发布（`catalog`、`resolution`、`installation`、`upgrade`、`publishing`、`bootstrap`）。
> **边界**：复用 Development Packaging 的包身份/清单/能力/版本契约与 Foundation 环境/文件/摘要/Git/资源定位；正式兼容与迁移判断由领域提供；Distribution 不另发 CLI（统一命名空间由 Foundation Agent CLI 提供）。

## 生命周期与依赖矩阵

| 阶段 | 包 | 职责 | 直接依赖 |
| --- | --- | --- | --- |
| 来源/候选 | `catalog` | 可信来源、包/能力/候选/快照、制品精确获取、核验、离线缓存与访问 | Development Packaging；Foundation Filesystem/摘要/Git；不依赖 Resolution/Installation |
| 求解/锁 | `resolution` | 多根需求统一求解、约束/能力/运行与研发闭包分开、确定性回溯、循环检测、拓扑排序、精确 `manifest.lock`、策略与冲突解释 | `catalog`（按需）、Packaging 契约；不依赖 Installation/Upgrade |
| 安装/卸载 | `installation` | 环境隔离、布局/平台映射、文件归属、文件级计划、暂存激活、事务与恢复、卸载/清理 | Packaging、Foundation；`resolution` 结果；不依赖 Upgrade/Publishing |
| 升级/迁移 | `upgrade` | 兼容评估、迁移路径/检查点、Agent/知识库/第三方技能升级与恢复 | `resolution`、`installation` 事务；领域迁移契约；不依赖 Publishing |
| 发布/组合 | `publishing` | 有效变化包、版本、可复现构建、制品摘要/签名、Bundle/releases 记录、部分失败证据 | Packaging；`resolution` 精确锁；Validation 结果；不依赖 Bootstrap |
| 引导 | `bootstrap` | 预锁定最小启动资源、launcher、环境/获取/配置、Agent 与知识库分阶段编排与恢复 | `publishing` 引导资源；`installation`、`resolution` 公开能力；不反向依赖领域实现 |

> 依赖方向：`resolution → catalog`（按需）；`installation → resolution/Packaging/Foundation`；`upgrade → resolution + installation`；`publishing → Packaging + resolution + validation`；`bootstrap → publishing + installation + resolution`；不得反向调用 Skill 私有脚本或 `dev/`。

## 文件级目标目录树

```text
agent/modules/platform/distribution/
├── README.md         # 本组导航、生命周期、职责与依赖矩阵
├── catalog/          # [1/6] model/sources/providers/{local,git,release,archive,external}/discovery/index/artifacts/trust/cache/access/interfaces/tests
├── resolution/       # [2/6] model/selection/constraints/graph/solver/strategies/conflicts/locking/profiles/interfaces/tests
├── installation/     # [3/6] model/environments/layout/platforms/mapping/ownership/planning/materialization/activation/transactions/recovery/removal/verification/interfaces/tests
├── upgrade/          # [4/6] model/assessment/comparison/compatibility/impact/paths/migrations/planning/execution/recovery/profiles/{agent,knowledge,external-skills}/interfaces/tests
├── publishing/       # [5/6] model/discovery/changes/versioning/building/integrity/bundles/validation/planning/destinations/execution/profiles/{agent,knowledge}/interfaces/tests
└── bootstrap/        # [6/6] model/launcher/environment/acquisition/runtime/configuration/planning/stages/{agent,knowledge,completion}/orchestration/recovery/interfaces/tests
```

## 公共约束

- 预览与执行共用精确计划/不可变计划；缺失必需能力或基线失配在写入前阻断；变化部分重新求解并预览授权。
- 运行依赖与研发依赖闭包分开；单个环境每包只激活一个版本；`manifest.lock` 独立格式版本，记录根需求/环境/策略/快照/精确版本/能力/来源/依赖/契约/制品摘要。
- 变更公开能力/契约破坏性时须新版本与迁移；未验证的兼容不得默认继承。
- 动态发现：Distribution 通过 Foundation 公开资源/环境与文件服务提供的能力发现已安装运行时与配置（`DIST ==> FOUND`）；不静态依赖 Foundation 全部实现，缺少必需基础能力时明确报告；具体到包由 catalog/installation/upgrade/publishing/bootstrap 的公开契约声明并纳入启用能力闭包检查。
- 自身基础自检可独立运行、按需接入 Validation；跨包验收归 `agent/dev/integration/`。
- 可点击链接仅指向现存文件（若子包 README 尚未落盘则用文本说明（当前设计已落盘））；各子包 README 详述输入输出/公开接口/兼容范围/失败处置与验收。
