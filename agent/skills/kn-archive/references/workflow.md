# kn-archive 工作流

1. preview 归档计划
2. apply 写章节
3. 验收后结清；失败只重试结清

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
