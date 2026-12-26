---
id: "FSD-{IDEA-ID}-{N}-{APP}-{MS}"
title: "{APP} MVP-{N} 功能规约"
version: "1.0.0"
status: "draft"
created: "{YYYY-MM-DD}"
updated: "{YYYY-MM-DD}"
parent: "ASD-{IDEA-ID}-{N}"
refs: ["../PRD-{IDEA-ID}-{N}.md"]
scope:
  fr: ["FR-{n}"]
  uc: ["UC-{n}"]
  br: ["BR-{n}"]
  ex: ["EX-{n}"]
---

# {IDEA-ID} {APP} MVP-{N} 功能规约

> 功能规约描述 MVP 内单个 APP/MS 的业务契约；实现详设由应用库 `DSD-*.md` 承载。保存到 `{DOC_DIR}/requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/fsds/FSD-{IDEA-ID}-{N}-{APP}-{MS}.md`，`id` 同文件名；归属标签由 `{APP}` / `{MS}` 的 slug 组成，可含连字符；MS 与 APP 同名时省略 MS，MS 以 APP 为前缀时只写去掉该前缀的增量后缀；须在本文 §6 标注来源实体 ID。

## 1. 功能范围

- 应用：{APP}（来源实体 ID 见 §6）
- 能力：能力示例
- 覆盖：FR/UC/BR/EX（按需列出）
- SSOT：PRD/ASD 路径（按需列出）

## 2. 业务术语与概念

- 示例概念：{示例概念}
- 示例字段：{示例字段}
- 示例口径：{示例口径}

## 3. 功能条目（FR）

> FSD 按 APP/MS 分配，列出完整宿主身份和阶段 FR。缺少 AC 时只留候选，不从验收编号推断能力。

- FR-001：{示例FR}
- FR-002：{示例FR}

## 4. 用例条目（UC）

- UC-001：{示例UC}
- UC-002：{示例UC}

## 5. 接口契约

### 示例接口

- 接口签名：{协议级签名；不展开实现方法}
- **入参**：{业务输入摘要}
- **出参**：{业务输出摘要}
- **业务规则（BR）**
  - BR-001：{示例BR}
  - BR-002：{示例BR}
- **异常与拦截（EX）**

| EX 编号 | 异常描述 | message（对外提示） | suggestions（建议） |
| ------ | ---- | ---- | ---- |
| EX-001 | {示例EX} | {示例EX} message | {示例EX} suggestions |

## 6. 元数据

元数据只在文首 frontmatter 维护；`parent` 指向同链 ASD，`refs` 填已核实来源，`scope` 与正文 ID 一致。未涉及的条目使用空数组，不另造编号。

`{APP}` / `{MS}` 的来源实体 ID 记入本文元数据；文件名只承载归属标签短形。
