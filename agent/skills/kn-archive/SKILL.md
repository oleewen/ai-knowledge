---
name: kn-archive
description: >
  把已核验知识要点归入章节。触发：/kn-archive。分流：实体构建 → kn-build。约束：交接不自动推动下一阶段。
---

# kn-archive

把已核验要点归入章节，交接不自动构建。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 核对计划与授权后写章节；验收后结清对应要点 | 自动启动实体构建（→ kn-build）；缺实体阻断归档 |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 预览、执行与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

交接不自动推动下一阶段。缺 Build 仍保持交接开放。

## 产出

已验收章节与开放交接。 脚本：`scripts/archive.py`。

## 评测 / 脚本

包内测试 `tests/test_skill_package.py`。路由样本 [routing.json](evals/routing.json)。

## 阶段知识交接

先用 `python3 scripts/archive.py stage-preview` 从标准输入读取 JSON。只读预览不授予写权限。退出 1 时检查冲突或输入错误。候选保留在缓冲区，只有 add 经事实门禁和授权后才进入章节流程，重复归档先加载已有记录。

```json
{
  "links": {"FR-1": ["FT-A", "FT-B#R1"], "FR-2": ["FT-A"]},
  "references": ["UC-A", "BR-B", "AC-001"],
  "verified": ["UC-A"],
  "existing": [],
  "incoming": [{
    "subject": "APP-A/MS-B/AS-C", "capability": "AC-A", "kind": "current",
    "scope": "退款时延", "version": "1", "effective": "2026-01-01",
    "verified_at": "2026-01-02", "recorded_at": "2026-01-03",
    "value": "315s", "requirement": "SR-A#limit", "evidence": "trace-42"
  }]
}
```

每条记录的 scope 限定到同一操作的一个事实。current 记录运行现状，requirement 记录现行要求，target 记录获批目标。目标不能证明上线。已证实的 315 秒现状可引用仍有效的 300 秒要求。同一事实值冲突时整批不上写。
