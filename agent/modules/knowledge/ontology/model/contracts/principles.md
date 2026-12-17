---
id: knowledge-principles
title: 知识库原则
version: "2.1"
tags: ["knowledge", "principles", "governance"]
---

# 知识库原则

与 [agent/rules](../../../../core/engineering/contracts/CONVENTIONS.md) 治理配套；细则以 ADR / 评审为准。

## 元原则（知识库语境）

知识库治理沿用组织级元原则 MP-01/MP-02 的精神：原则可执行、可验证。组织级 MP/AP 见 [architecture.md](../../../../core/engineering/contracts/architecture.md)。

## 知识库原则

| ID | 名称 | 分类 | 陈述 |
| --- | --- | --- | --- |
| KP-01 | 单一事实源 | knowledge-management | 知识实体单点定义；引用遵守 [引用规范](../../../federation/contracts/federation.md)，关系按 [实体关系模型](relations.md)双向同步（含其明确例外）。 |
