# docs-okf 索引 schema

本文件保留入口。文件分类、SQLite 表职责、节点键、图与联邦、校验门禁、trust-v2、FTS 排序和命令契约的唯一真源见 [OKF 文件级索引规范](../../../semantics/schema/okf-index.md)。

用户 build 入口是 `okf-build.sh`，构建 SQLite 后同步 `INDEX-GUIDE` 的 `okf` 佐证块与根 `AGENTS.md` 的优先规则。内部 `okf-index build` 仍是纯 SQLite 入口，不维护外部契约块。
