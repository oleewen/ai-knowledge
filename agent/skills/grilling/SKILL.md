---
name: grilling
description: >
  逐轮盘查需求、问题、观点或决策，查证事实，用反例检验推理并与用户收敛共识。
  用于 $grilling、/grilling、grill me 或明确要求追问、质疑假设、挑战方案的对话。
  普通问答、直接实现和单次文档审查不主动进入访谈。只读追问，单独调用不启动 SDD。
---

# Grilling 追问盘查

## 边界

| 负责 | 不负责 |
| --- | --- |
| 查证事实，挑战关键假设，逐轮消除影响结论的疑点 | 替用户决定取舍、擅自更换目标或执行方案 |

## 最短路径

1. 先读 [gates.md](references/gates.md) 确认范围与停点。
2. 按 [workflow.md](references/workflow.md) 选择本轮问题。复杂问题一次一问，简单且相互独立的问题可一次问两到三题。
3. 回答模糊、推理跳跃或偏离主线时查 [gotchas.md](references/gotchas.md)。

## 最少输入 / 风险约束

给出一个待盘查的需求、问题、观点或决策即可。确认共识不授予写入或实施权限，见[授权边界](references/gates.md)。

## 产出

在对话中交付共识、关键依据及未决项。按需补充验收场景、排查结论或决策记录。

## 评测 / 脚本

源码包的路由与行为案例见 `evals/`，隔离安装回归见 `tests/test_distribution.py`。运行时无需脚本。
