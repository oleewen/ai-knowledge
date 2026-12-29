# kn-archive 工作流

## 按原文归档（隔离验收）

一次计划只处理一个库、一份 overview 和一个已有章节的二级标题。先核实来源、归属和冲突，串行执行。下面各步均须提供 `--root`、`--authorized` 和 `--governance-pass`。不推送，不自动构建。

1. 用 `prepare` 指定库内 `--overview`、`--chapter`、`--anchor`、验收依据版本 `--basis`、拟验收的完整章节 `--content`，每条原文各传一次 `--entry`（含标记）。可用 `--overview-key` 指定实际相对链接。变更限于对应小节。结构化变更先按交接契约登记，删除另行授权。
2. 核对返回的起点、独立批次、计划、章节差异与依据。当前提交已有所选原文时复用，否则仅补入所选原文和必要行结构。临时计划与进度位于工作树 Git 目录内的 `.handoff-plans/`。目标有暂存差异、章节有未提交变更或 Git 操作未结束时先停写核对。
3. 章节验收通过后执行 `apply`，携带 `--chapter-accepted`、`--plan-id`、`--approve` 和重新核实的同一 `--basis`。依据由调用方核实。完成提交记录起点、计划与批次，工作区仅移除唯一匹配的验收原文。部分成功时复核 `remaining`，用同一参数执行 `retry-settle`，只处理余项。
4. 验收失败保留原文。进度、分支或提交不符时停止，人工对照提交差异、工作区与临时计划，禁止重放。Git 引用、工作区和进度分步更新，中断后若未能核对一致，先恢复一致再重新验收。旧 `--keys` 不授予结清权限。非 Git 的旧章节预览与写入不能结清 overview。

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
