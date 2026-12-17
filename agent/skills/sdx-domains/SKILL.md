---
name: sdx-domains
description: >
  创建或修订公司库的域架构总图 DOMAIN-MAP.md 与 DOMAIN-{BD-ID}.md，说明 BD/BSD-L1 如何支撑 VC。
  触发：/sdx-domains、公司域架构、company/domains、价值链与业务域归属梳理。
  分流：单解决方案交付包 → sdx-solution；系统/应用需求分析 → sdx-analysis。
  约束：仅 KNOWLEDGE_TYPE=company；参数向导；写前意图澄清；当前单元；烤干后 C/M/G/F（无 S）。
---

# sdx-domains

围绕已有 knowledge 实体写公司级归属与边界；实体定义仍以 `knowledge/` 为准。

## 边界

| 负责 | 不负责 |
| --- | --- |
| `{DOC_DIR}/domains/DOMAIN-MAP.md`；`DOMAIN-{BD-ID}.md` | 新建 knowledge 实体或改其关系 |
| 已核实 VC/BD/BSD-L1/CAP 与 PL 纯 ID 映射 | 代写 SOLUTION/ANALYSIS/FEATURE/PRD |
| 总图映射块或单域章节当前单元 | 日期主题 ID；套用解决方案七章 |

## 最短路径

1. [gates.md](references/gates.md) — 当前段、语义停问
2. [workflow.md](references/workflow.md) — 定位、生成、校验脚本
3. 概念 → [core-concepts.md](references/core-concepts.md)；验收 → [quality-checklist.md](references/quality-checklist.md)
4. 异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

`.docsconfig` 确认 `company` 与 `DOC_DIR`；当前段（总图映射块或单域一节）；已有 `BD-ID` 与证据。缺层/缺证据停写。保留既有文件名与 id；禁止静默迁移。

## 产出

`{DOC_DIR}/domains/DOMAIN-MAP.md`；`{DOC_DIR}/domains/DOMAIN-{BD-ID}.md`。模板：[domain-map-template](assets/domain-map-template.md)、[domain-template](assets/domain-template.md)。

```bash
bash "$SKILL_DIR/scripts/validate-domains.sh" --file "$DOC_DIR/domains/DOMAIN-MAP.md"
```

## 评测 / 脚本

运行时：`scripts/validate-domains.sh`（Bash 5+）。维护：聚合 `--suite sdx-domains`。判分 [grader.md](agents/grader.md)；用例 [evals.json](evals/evals.json)。SKILL 骨架 SSOT：[skill-skeleton.md](../../modules/core/development/contracts/skills/skill-md.md)。
