# 核心概念

## 来源与目标

- 来源：knowledge overview 文件或 overview 加锚点。原始资料目录 solutions、ideas、analysis、features、requirements 先经 docs-extract 提炼，不在本技能直接读取。
- 标准目标：overview 表格行内副标题链接。
- 锚点只限制本轮读取范围，不改变目标解析规则。
- 目标章节应与同层 README 和章节结构一致；不一致时停问。

## 第三列 delta

A/U/D、覆盖判定和删除证据要求统一见 [modules/knowledge/instance/contracts/overview.md](../../../modules/knowledge/instance/contracts/overview.md#第三列增量语义)。本技能只消费已核实的待归档项；目标成功后才回写，具体动作见 [workflow.md](workflow.md#3-写目标章节)。

## 简写与路径

先解析来源和目标，再读文件。路径含空格时加引号；短横线、空格、数字相邻时使用「到」或箭头，避免误切。

## 设计原则

1. 确认书先行：未收口、未获写前 C 不写目标。
2. 先读后写：overview、目标章和同级体例先核实。
3. 目标为锚：正文服从目标结构，来源只提供事实。
4. 冲突显式：列出冲突并逐点裁决，不静默选边。
5. delta 闭环：先落目标，再清第三列；D 先落实删除。
6. 索引壳克制：只导航，不复制业务事实。
7. 不替 docs-build：不造或批量改实体 ID、索引实体。
