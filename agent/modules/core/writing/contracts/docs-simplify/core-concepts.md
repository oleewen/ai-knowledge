# docs-simplify 核心概念

## 写作原则

写作原则唯一真源：[modules/core/writing/contracts/simplify.md](../simplify.md)（A 结构 / B 简明 / C 真源）。本技能不另设文风规则；失误边界见 [anti-patterns.md](../../../../../skills/docs-simplify/references/anti-patterns.md)。

## 单元形态

| 形态 | 含义 |
| --- | --- |
| 文件 | 整篇目标 Markdown |
| hunk | 用户确认的可定位片段；范围外只读对照 |
| 批次 | 已确认的多文件清单，作为一个当前单元 |

## 与协议内 simplify 遍

单元推进协议内的 simplify 遍只改善烤干修订的 hunk，不另开本技能完整环。revise 已 grilled 后，可独立启动本技能并限定 hunk。
