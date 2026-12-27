---
name: sdx-design
description: >
  基于 PRD、架构基线和适用 FSD 交付每应用每 MVP 一份 DSD。
  触发：/sdx-design、DSD、内部幂等表与事务边界。
  分流：对外承诺 → sdx-fsd；架构分配 → sdx-architecture。
  约束：默认应用库；参数向导；写前意图澄清；当前单元；烤干后 C/M/G/F（无 S）。
---

# sdx-design

只读消费有效规约，交付应用详细设计。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 每应用每 MVP 一份 DSD | 重定义外部承诺 |
| 只读消费规约原件并核对归属和摘要 | 安装 architecture 或 function-spec 技能 |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 消费规约、详设与校验
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

缺必要规约阻断正式详设。ASD 不能替代 FSD，见[授权与停点](references/gates.md)。

## 产出

`DSD-*.md`。脚本：`scripts/design.py`。

**阶段交接**　DSD 按操作落实 APP/MS/AS，逐条核对同 MS 的 AC。API 默认关联同 MS 的唯一主要 AS，条件分发列出条件、目标和未匹配处理，简单入口凭实现依据豁免。内部 AS 可无直接入口。DE 按实关联 AGG，VO 可跨聚合复用，DMS 按需建立。

## 评测 / 脚本

源码测试 `tests/test_skill_package.py`。路由样本 `evals/routing.json`。
