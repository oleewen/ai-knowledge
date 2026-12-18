# Validation 校验组（3 包，目标态）

> **定位**：统一只读校验的协议、执行与报告：`contracts`、`engine`、`reporting` 三个独立发布包；现有质量契约见 [contracts/quality.md](contracts/quality.md)。
> **边界**：本页仅维护导航、架构、依赖与接入说明；领域规则、事实核验与修复归领域与调用方，机器检查不替代事实核验。

## 文件级目标目录树

```text
agent/modules/platform/validation/
├── README.md              # 本组导航、架构、依赖与接入说明
├── contracts/             # [1/3] 注册协议、请求/结果/覆盖 Schema、兼容与示例
├── engine/                # [2/3] discovery/scenarios/scope/planning/execution/adapters/results/coverage
├── reporting/             # [3/3] 标准结果离线消费、渲染/比较与隐私
└── contracts/quality.md   # 现有质量契约（已落地，不属于独立包）
```

## 公开接口与退出码

- Engine 公开 `discover`、`plan`、`validate`、`aggregate`，对应 `validate list/plan/run/aggregate`；独立输出标准 JSON，按需调用 Reporting；显式要求的报告无法交付时单报错误并保留校验结论。
- 退出码：`0` 通过、`1` 失败、`2` 未完成；失败与缺项并存返回 `1`，报告保留全部缺口；缺必需项须指出检查项与原因；禁止把未知/缺失检查汇总为通过。
- 只读执行：`validate` 全程不写入目标目录；修复与业务验收归调用方。

## 接入方式

- 领域在自身包内维护稳定规则编号与公开只读检查器，并向 Engine 注册；Engine 只从已激活安装清单发现与注入，不硬编码领域实现。
- 依赖：`engine → contracts`；`reporting → contracts`；按需复用 Foundation 基础（文件/摘要/Git/资源定位）与 Writing（报告模板）。不反向依赖领域写入实现或 Skill。

## 验收

- 独立安装、契约兼容、缺失输入、基线漂移、缺包与来源不可读、历史入口兼容；跨包组合与领域接入由 `agent/dev/integration/` 验收；未执行项标 `NOT_RUN`。
