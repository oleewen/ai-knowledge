---
name: sdx-function-spec
description: >
  依据可核验 ASD 分配独立编写 FUNCTION，定义行为、接口、事件、重试、兼容和验收承诺。
  触发：/sdx-function-spec、功能规约、对外承诺。
  分流：架构分配 → sdx-architecture；内部实现 → sdx-design。
  约束：参数向导；写前意图澄清；当前单元；烤干后 C/M/G/F（无 S）。不复制架构模板。
---

# sdx-function-spec

按应用编写 FUNCTION，复用 Architecture 规约能力。

## 边界

| 负责 | 不负责 |
| --- | --- |
| FUNCTION 行为、接口、事件、重试、兼容和验收 | 重新分配应用职责（→ sdx-architecture） |
| 独立修订规约 | 不复制架构模板 |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 规约编写与校验
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

须有可核验 ASD 分配和需求基线。每份 FUNCTION 以 ASD 为父。

## 产出

`FUNCTION-*.md`。脚本：`scripts/function_spec.py`。

## 评测 / 脚本

包内测试 `tests/test_skill_package.py`。路由样本 [routing.json](evals/routing.json)。
