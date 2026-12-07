# docs-okf 推进协议（binding）

轻流程自有 workflow：**无**单元循环、**无**强制 `C/M/G/S/F` / grilling。参数收口后按选定模式执行；失败即停。受众交付见 [audience A/B（含 OKF）](../../../protocols/quality/audience.md#轻流程-ab含-okf)。误用见 [anti-patterns.md](anti-patterns.md)。

配置与路径硬门禁以 [path-resolution.md](path-resolution.md) 为 SSOT；本文件只列会话停点。

## 执行前

- 收口目标工程、模式（`refresh`/`validate`/`dry-run`）及可选 bundle；已明确不重问
- 读取目标工程 `.docsconfig`；无效或缺键 → 停，不猜路径、不回退仓库内 `agent/`
- `KNOWLEDGE_TYPE=meta` → 两 Shell 入口均须显式 `--bundle` 与 `--layer`

## 必须停下

| 情况 | 处理 |
| --- | --- |
| `.docsconfig` 缺失/不可解析/缺键 | 停；config 用 docs-install；缺 `KNOWLEDGE_TYPE` 勿重装 knowledge |
| bundle 或技能 scripts 目录不存在 | 停；核对目标路径与安装软链 |
| 任一步非零退出 / 校验 ERROR | 停流水线；保留诊断与已写 frontmatter；ERROR 不得降为 WARN 后继续 |
| 缺九章骨架 | 转 docs-indexing；本技能不补造 |
| 缺第四章 `docs-build:entity-index` 标记块 | 转 docs-build；本技能不补造 |
| knowledge-links 缺配置、旧格式或越界 | 停；见 [federation-config](../../../semantics/linking/federation.md#knowledge-links-路径契约) |

## 写后

摘要列 bundle、frontmatter 写入、统一校验结果、未核实范围及第四章导航块状态；未执行检查明确标注。报告不得再输出事实状态或 `facts.review`；事实真实性由写前冲突门禁负责。dry-run 标「仅预览」。不引入 grilling 环。
