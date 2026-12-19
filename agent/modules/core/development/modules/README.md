# Modules 模块规范（Development · 独立包，目标态）

> **定位**：规定独立模块包的布局、边界、架构约束、接口与脚手架；依赖 `development/packaging`。
> **边界**：本页是目标态规范。现行静态审计规则见 [依赖与架构图规则](../contracts/dependencies.md)。

## 当前实现

[清单](manifest.yaml) 声明 [Python 入口](__init__.py)。`check_module(root)` 核对模块名与源码路径、README 和包内测试入口。只对源码包执行布局检查，安装树按公开导出核验。

## 负责与不负责

| 负责 | 不负责 |
| --- | --- |
| 模块最小结构与文件职责；README、manifest、contracts、schemas、templates、src、tests 约定 | 具体领域语义、业务规则与正式模板（归各领域模块） |
| 模块边界与依赖方向约束：禁止模块反向依赖 Skill，禁止正式运行依赖 `dev/` | Skill 编排、路由与平台适配（归 Skills） |
| Python API、CLI、契约、Schema、模板与校验器的设计/兼容要求 | 仓库级执行器与源码审计工具（归 `agent/dev/`） |
| 按参数契约生成模块骨架；声明公开入口 | 业务实现与知识库数据迁移 |

## 文件级目标目录树

```text
agent/modules/core/development/modules/
├── README.md          # 包边界、文件级树、公开接口与验收条件
├── manifest.yaml      # 包身份/版本/依赖/公开导出（目标态）
├── manifest/          # 模块清单类型扩展与 Schema 引用
├── layout/            # 最小目录与文件职责；共同读改写就近合并
├── testing/           # 模块级回归、夹具与契约断言
├── scaffolding/       # 按参数契约组合模板生成模块骨架
├── architecture/      # 模块边界、依赖方向、公开/私有边界约束
├── interfaces/        # Python API、CLI、契约、Schema、模板、校验器设计规范
├── contracts/         # 现有规范文档（已落地，不作为独立包）
└── tests/             # 目标回归；未落地前不伪装为可执行入口
```

## 公开输入输出

- 输入：模块源码树（README、manifest、contracts、schemas、templates、src、tests）、导出声明、依赖声明与脚手架参数。
- 输出：布局与依赖方向检查结果、私有引用诊断、可复现骨架与接口契约。
- 版本：规范包版本与 `packaging` 清单契约版本分离；破坏性接口变更需提升版本并明确迁移。

## 依赖与边界

- `modules → packaging`（必选，直接依赖）：共用 `kind + name`、`version`、运行/研发依赖用途、能力与导出规则。
- `modules` 不依赖任何 Skill（ARCH-01）；模块文件不得引用 `skills/`；正式运行代码不得引用 `dev/`（ARCH-03）。
- `modules` 不反向依赖 `evaluation` 或 `skills`；仓库审计工具可检查模块，但模块不得反向调用 `dev/`。

## 独立升级验收条件

- [ ] 规范与清单契约可独立安装、定位，不要求预装 Skills、Evaluation 或领域实现。
- [ ] 布局、接口、脚手架、依赖方向检查分别通过；未运行检查标 `NOT_RUN`，不得算通过。
- [ ] 跨包引用只使用提供方 `exports` 中的公开入口；私有调用阻断并报告定位。
- [ ] 破坏性规则变更显式提升规范或清单契约版本，受影响消费者重新验收。
