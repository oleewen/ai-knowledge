# Skills 模块规范（Development · 独立包，目标态）

> **定位**：规定可发布 Skill 的最小必选结构、条件扩展、触发路由、渐进披露、编排与平台适配边界；依赖 `development/packaging`。现行布局参考 [技能目录约定](../contracts/skills/tree.md) 与 [技能正文约定](../contracts/skills/skill-md.md)。

## 当前实现

[清单](manifest.yaml) 声明 [Python 入口](__init__.py)。`check_skill(root)` 核对技能身份、入口元数据、正文唯一一级标题及引用索引，返回技能身份。

## 负责与不负责

| 负责 | 不负责 |
| --- | --- |
| 可发布 Skill 最小必选文件：`SKILL.md`、`manifest.yaml` 等 | 领域正式模板、分析方法与业务规则（归领域模块） |
| `agents/` 仅平台适配；`references/` 渐进披露；`evals/` 与 `tests/` 分工 | 评测公共模型与判分校准（归 Evaluation） |
| 路由只维护技能族与意图分流；编排只做参数、授权与薄编排 | 跨包私有实现、领域实现副本（禁止） |
| 平台元数据与分发边界；运行资源不指向未安装研发材料 | 仓库级测试/评测运行器（归 `dev/`） |

## 文件级目标目录树

```text
<skill-name>/
├── SKILL.md                 # 触发、边界、最短路径、最少输入/产出（唯一 H1）
├── manifest.yaml            # 必选：kind: skill、name、version、dependencies、exports、distribution
├── agents/
│   ├── openai.yaml          # 平台发现元数据
│   ├── grader.md            # 评测判分语义
│   └── analyzer.md          # 可选：失败归因
├── references/
│   ├── README.md            # 渐进披露索引（引用 ≥4 文件时）
│   ├── workflow.md          # 主线步骤与编排
│   ├── gates.md             # 授权、停点与失败恢复
│   ├── parameters.md        # 可选：专属参数
│   ├── quality-checklist.md # 可选：验收清单
│   ├── anti-patterns.md     # 可选：误用与纠正
│   ├── gotchas.md           # 可选：症状与处置
│   └── handoff.md           # 可选：复杂交接
├── assets/                  # 交互示例与提示材料；正式模板归领域模块
├── scripts/                 # 仅参数转换、平台适配与薄编排
├── tests/                   # 确定性编排回归、夹具与驱动
└── evals/                   # 专属用例、判分、失败分析与校准；不放运行产物
```

## 公开输入输出

- 输入：用户意图、Skill 参数、领域公开契约与平台能力声明。
- 输出：符合 Skill 契约的编排结果、诊断与交付物；需要评测材料时按 Evaluation 公共模型输出断言证据。
- 版本：Skill 包版本、路由/协议版本与评测用例版本分别管理；破坏性变更必须新版本并说明迁移。

## 依赖、编排与边界

- `skills → packaging`（必选）：清单、身份、版本、依赖用途与公开资源规则。
- Skill 可以依赖模块公开契约，并通过 Foundation Agent CLI 发现已安装命令；不得静态依赖全部提供方，重名不得静默覆盖。
- 跨技能只按意图、上下文和交付物契约交接；不得引用另一个 Skill 的未导出私有路径（ARCH-02）。
- 正式运行不得引用 `dev/`（ARCH-03）；研发测试/评测资源不得打入运行包。
- 脚本只做专属编排、参数转换与薄适配；领域模板、校验实现与业务规则留在对应领域模块。

## 独立升级验收条件

- [ ] 技能目录最小必选文件齐全，`manifest.yaml` 声明直接依赖、必要能力与契约范围。
- [ ] `SKILL.md` 唯一 H1；路由与协作协议引用 Collaboration 公开契约，不复制流程条文。
- [ ] 运行资源与研发资源分离；跨包引用只使用对方 `exports`，无私有调用。
- [ ] 确定性编排回归与 `evals/` 行为评测分开报告；未运行评测标 `NOT_RUN`。
