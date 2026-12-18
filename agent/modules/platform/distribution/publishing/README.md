# publishing · 版本、构建与发行（目标态）

> **定位**：仅发行有效变化包；单包发行独立于验证组合；固定提交、版本、制品摘要与验收范围；`releases/` 记录 Profile/Bundle/验收依据。`model/ discovery/ changes/ versioning/ building/ integrity/ bundles/ validation/ planning/ destinations/ execution/ profiles/{agent,knowledge}/ interfaces/ tests/`。
> **边界**：不发行知识库内容发布（目标入口 kb-publish）或第三方技能更新（目标入口 agent-upgrade）；不隐式推送、打 Tag 或修改全局配置。

## 文件级目标目录树

```text
agent/modules/platform/distribution/publishing/
├── README.md        # 边界、目录树、公开接口与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── model/           # 有效变化/版本/制品/组合/发布点模型
├── discovery/       # 有效制品/声明/契约变化发现
├── changes/         # 消费者只因自身变化重新发行
├── versioning/      # yyyy.MM.dd.N 独立版本；不可变正式版本
├── building/        # 固定提交构建；按清单可复现；不嵌套自身依赖
├── integrity/       # SHA-256、来源、策略签名核验
├── bundles/         # Profile 需求 vs Bundle 独立版本锁定 + 验收范围 + 离线集合
├── validation/      # 必要回归/行为评测/消费者兼容/隔离安装/组合验收门禁
├── planning/        # 发布计划与目标
├── destinations/    # 包 Tag（modules/、skills/、bundles/ + v 版本）、releases/ 记录
├── execution/       # 单包发行与组合发布；部分远程失败停写保留证据
├── profiles/        # agent / knowledge 发行 Profile
├── interfaces/      # 公开 API
└── tests/           # 未变化包不发行、Tag/制品格式、失配阻断、继承凭证、部分失败
```

## 发行与组合复现

- 仅发行已验证组合；按有效制品/声明/契约识别变化包；每包独立分配 `yyyy.MM.dd.N`（正式版本不可覆盖、废弃/撤回/替代另记）；正式构建固定已提交源码，开发构建另标；研发资源单独变化需发行时递增所属包版本。
- `releases/` 组织：`packages/{modules,skills}/<name>/<version>`、`bundles/<profile>/<bundle-version>`、`indexes`；Git 保存元数据和验收依据，制品独立交付；Tag 分 `modules`/`skills`/`bundles` 命名空间，版本段 `v` 前缀。
- Profile 表达需求；Bundle 独立版本锁定精确制品及验收范围，可导出完整离线集合；复用证据须匹配版本、摘要、能力与环境；必要回归、行为评测、消费者兼容、隔离安装、组合验收缺失时阻断。
- 知识库四层统一 `yyyy.MM.dd`（由版本+提交定位），保留同日重发条件/文件白名单/分支流程/`docs-publish: version yyyy.MM.dd` 标记；消费端兼容与升级独立判断；提交/推送/远端动作需明确授权；部分失败立即停止并保留各目标/引用/制品/检查点，明确授权后恢复/续；可重建派生产物失败单列告警。
- `agent-publish` Skill 编排本包与 `agent-install` 按锁复现；不并入知识库发布或第三方技能更新。

## 依赖与验收

- 依赖 Development Packaging、Foundation、Resolution 精确锁与 Validation 结果；不依赖 Upgrade/Bootstrap/Skill/`dev/`。
- 验收：变化发现与版本/Tag/制品格式、未变化包不发行、精确锁复现、摘要失配阻断、未验证组合拒绝、验收证据复用条件、部分远程失败与恢复证据。

## 公开输入输出

- 输入：已提交源码/提交、包清单与变更集、精确锁/能力/契约、Profile 与验证组合、组验收结果（回归/行为评测/消费者兼容/隔离安装）、发布目标与授权。
- 输出：仅变化包的 `yyyy.MM.dd.N` 版本、可复现制品与 SHA-256/签名、包级 Tag（modules/、skills/、bundles/）、`releases/`（packages/、bundles/、indexes）验收记录、Bundle 离线集合与部分远程失败证据/检查点；失配或未验证组合阻断。
