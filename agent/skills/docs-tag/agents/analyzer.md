# docs-tag 失败分析

输入：请求、实际响应/操作、[grader](grader.md) 证据与对应 eval。只分析已观察失败。

| 失败类 | 检查入口 |
| --- | --- |
| 误把提炼、术语修订、索引当 tag | [SKILL.md](../SKILL.md)、[anti-patterns](../references/anti-patterns.md) |
| 重复确认、未经选词写入、擅自续阶段或扩文件 | [gates.md](../references/gates.md) |
| 命令不可用、路径推断或产物格式不符 | [workflow.md](../references/workflow.md)、[脚本](../scripts/keyword_tag.py) |
| 命中范围错误、正文丢失或兼容回归 | [gotchas.md](../references/gotchas.md)、[tests](../tests/) |
| 无结果证据就宣称成功 | [grader.md](grader.md) |

每项：现象与证据、根因、P0/P1/P2、最小修复位置、对应回归。先复现再验证；行为 eval 与脚本测试不互相替代。
