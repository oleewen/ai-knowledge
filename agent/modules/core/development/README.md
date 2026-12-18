# 开发规范模块（Development，4 包）

> **定位**：面向技能与模块作者的跨工程开发能力导航，维护包清单与依赖契约、模块与技能布局、脚手架与行为评测模型。现行静态审计规则见 [依赖与架构图规则](contracts/dependencies.md)；共享清单契约目标态见 [Packaging](packaging/README.md)。
> **边界**：本组提供可分发到其他工程的规范；仓库专用执行器归 `agent/dev/`。本页是目标态导航，不代表 4 个包均已落地独立清单。

## 独立发布包

| 包 | 职责 | 目标 README（未落地） |
| --- | --- | --- |
| `packaging` | 清单 Schema、身份 `kind + name`、发行版本、依赖用途、能力启用、公开导出与派生产物 | 已落地目标契约：[packaging/README.md](packaging/README.md) |
| `modules` | 模块最小结构、布局、架构约束与脚手架；禁止模块反向依赖 Skill | `agent/modules/core/development/modules/README.md` |
| `skills` | Skill 最小必选结构、条件扩展、路由/编排边界、平台适配与薄脚本约束 | `agent/modules/core/development/skills/README.md` |
| `evaluation` | 独立于 Skills 的行为评测公共模型：用例、断言、证据、判分、分析与校准 | `agent/modules/core/development/evaluation/README.md` |

## 依赖矩阵

- `modules → packaging`、`skills → packaging`：共用清单、身份、版本范围、依赖用途、能力声明、导出与分发边界。
- `evaluation` 独立于 Skills 与 Modules：只消费 Packaging 的包身份与依赖声明契约，不要求安装任何具体 Skill；Skill 按需消费 Evaluation 的用例/断言/证据模型。
- `modules`、`skills` 只是可分发规范与脚手架，不进入运行闭包；实际领域实现和正式模板归各领域包。
- 本组不依赖 Foundation、Collaboration、KRS 等运行时实现；若规范文档引用这些包，只做文档链接与职责边界说明，不在正式运行代码中形成运行依赖。

## 依赖事实来源

| 事实来源 | 说明 |
| --- | --- |
| 声明依赖 | 各包 `manifest.yaml` 的 `dependencies` 中直接声明，区分必选与按能力启用；运行与研发用途分开 |
| 动态发现 | 运行入口通过公开注册协议按声明查找已安装能力；不得读取私有无导出文件 |
| 实际调用 | 只看运行代码真实调用的公开导出/资源；说明链接、示例路径不等于运行依赖 |

## 文件级目标目录树

```text
agent/modules/core/development/
├── README.md                    # 本组导航、依赖矩阵与职责边界
├── contracts/                   # 现有静态契约（已落地）
│   ├── dependencies.md          # ARCH-01..10 依赖/引用/分发审计规则
│   └── skills/                  # Skill 布局与 SKILL.md 骨架契约
├── packaging/                   # [1/4 独立包] 清单、身份、版本、依赖用途、能力、导出、派生（目标/部分已落地）
│   ├── README.md                # 已落地的目标态契约说明
│   ├── manifest/                # 清单 Schema 与类型扩展
│   ├── identity/                # kind + name 唯一身份
│   ├── versioning/              # yyyy.MM.dd.N 发行版本与范围
│   ├── dependencies/            # 运行/研发/条件能力依赖与闭包边界
│   ├── capabilities/            # 命令→命名能力→直接依赖与兼容范围
│   ├── exports/                 # 公开导出与私有/示例路径边界
│   ├── distribution/            # 运行资源、研发资源、构建输入与不发布物
│   └── derived/                 # 派生产物、源摘要与复现
├── modules/                     # [2/4 独立包，目标/未落地]
│   ├── README.md                # 边界、文件级树、公开接口、依赖与验收
│   ├── manifest/                # 模块清单类型扩展
│   ├── layout/                  # README/manifest/contracts/schemas/templates/src/tests 职责
│   ├── testing/                 # 包内回归、夹具与契约断言
│   ├── scaffolding/             # 骨架生成与参数契约
│   ├── architecture/            # 模块边界、接口与依赖方向约束
│   └── interfaces/              # Python API、CLI、契约、Schema、模板、校验器设计规范
├── skills/                      # [3/4 独立包，目标/未落地]
│   ├── README.md                # 边界、文件级树、公开接口、依赖与验收
│   ├── manifest/                # 技能清单类型扩展（必选 manifest.yaml）
│   ├── layout/                  # SKILL.md、agents、references、scripts、tests、evals、assets 最小结构
│   ├── testing/                 # 确定性编排回归与夹具
│   ├── scaffolding/             # 技能骨架生成与条件扩展
│   ├── entrypoint/              # SKILL.md 触发与最短路径
│   ├── routing/                 # 技能族、意图分流与协作协议绑定
│   ├── references/              # 渐进披露内容契约
│   ├── orchestration/           # 编排与公开调用边界
│   └── platforms/openai/        # 平台发现与元数据（仅平台适配）
└── evaluation/                  # [4/4 独立包，目标/未落地；独立于 Skills]
    ├── README.md                # 边界、文件级树、公开接口、依赖与验收
    ├── cases/                   # 路由、回答、交互、执行、产物、集成场景用例
    ├── assertions/              # 逐断言声明证据；pass/fail/not-run/inconclusive
    ├── evidence/                # 证据绑定、脱敏与可追溯标识
    ├── grading/                 # 判分规则与阈值
    ├── analysis/                # 失败归因
    ├── calibration/             # 判分校准与争议样本
    ├── reporting/               # 评测报告与门禁汇总
    └── regression/              # 与已确认基线的退化比较
```

## 公开输入输出与版本范围

- **Packaging**：输入 `manifest.yaml`、目录树、公开引用与分发声明；输出规范化的包身份、版本、依赖用途、能力、导出与派生产物校验结果。清单格式、公开契约与数据格式分别版本化。
- **Modules**：输入模块目录、README/清单/测试与导出声明；输出模块布局、架构与接口规范检查以及可复现脚手架。模块规范版本独立于具体模块包版本。
- **Skills**：输入技能目录、`SKILL.md`、`manifest.yaml`、`references/`、`agents/`、`scripts/`、`tests/`、`evals/`；输出技能布局、路由、编排与调用边界检查。脚本只做专属编排、参数转换与薄适配，不得引用私有实现或复制领域实现。
- **Evaluation**：输入评测用例、断言、证据、评分模型与运行条件；输出逐断言结论（`PASS`/`FAIL`/`NOT_RUN`/`INCONCLUSIVE` 映射到评测语义）与门禁结论。评测独立运行；确定性测试通过不得替代未执行的行为评测。

## 交付与升级验收

- 独立清单、独立版本、直接依赖声明齐全；`modules`、`skills` 对 `packaging` 的依赖无环，`evaluation` 不被 Skills 反向依赖。
- 清单约束、骨架生成、平台适配、判分校准与退化比较可分别验证；未运行检查不得计为通过。
- 可点击链接仅指向已存在文件；未落地目标 README/目录用代码字体标注，不伪造入口。
