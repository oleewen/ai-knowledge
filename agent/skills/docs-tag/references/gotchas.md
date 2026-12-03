# docs-tag 排障

症状 → 处置。误用见 [anti-patterns.md](anti-patterns.md)；停点见 [gates.md](gates.md)；命令见 [workflow.md](workflow.md)。

| 症状 | 检查与处置 |
| --- | --- |
| phase 2 未匹配、无 ✅ | 查目标文件、本地锚点与正文；不抓 HTTP；勿凭空补 ✅。HTML 锚点紧接标题时读至下一同级/上级标题 |
| 附录刷新后重复小节 | 核标题、列表与代码围栏格式；旧 `<!-- spec-tags -->` 仅兼容读 |
| YAML 解析失败 / 单引号未闭合 | 现行附录非通用 YAML；失败不刷新标记。旧字面 `"API"模式` 仍按字面兼容 |
| 扫错库 / 默认 scan-dir 不对 | 显式 `--scan-dir`；默认不依赖 DOC_DIR 目录名 |
| 候选被 Kafka/Redis/HTTP 或 APP/MS/API 占满 | 查脚本 `GENERIC_PROPER_NOUNS`；glossary 新缩写同步补 — [algorithm](algorithm.md) |
| 本域统一语言被误滤 | 从该常量移除该词；勿改停用词语义「放行」通用专有名词 |
| `--selected`/`--ignored` 报错 | 词内无逗号；至少一类非空；keywords∩ignores 须空。取消 ≠ 接受全部；未分类不写入 ignores |
| 无附录跑 phase 2 | 先扫描、选词、写附录；不能以空关键词清现有标记 |
| 表列刷新错位 | 行首 `\|` 使副标题为 `parts[2]`；只刷该列，其他列 ✅ 保留 |
| 模板占位注释触发 ✅ | 匹配前移除 `<!-- … -->`；正文与代码块仍参与 |
| Agent 调了 `--phase 1`/`all` | 拆为 `1-scan`/`1-write`/`2`/`3`；取消或 EOF 不续跑旧词 |
| 摘录缺视角当业务空集 | 来源仅认五视角链接式 H2；止于下一 H2 或 `---`；缺视角先警告 |
| 验收表 ✅ 进了摘录 | 只摘录视角节内「主标题 / 副标题」标记行 |
| 手改摘录表被冲掉 | 脚本只换连续数据行；缺表失败不补建模板 |
| `3`/`excerpt` 零摘录 | 先分无 ✅、缺视角、标题格式；是否接受空集见 gates |
| 套件缺 pytest/hypothesis/PyYAML | 安装后再跑 `--suite docs-tag`；缺依赖 ≠ 通过 |
