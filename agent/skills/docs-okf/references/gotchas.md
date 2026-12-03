# docs-okf 排障

症状 → 处置。误用见 [anti-patterns.md](anti-patterns.md)；门禁见 [gates.md](gates.md)；路径见 [path-resolution.md](path-resolution.md)。

| 症状 | 检查与处置 |
| --- | --- |
| 配置无效却猜到了 application/agent | 禁止回退；按 path-resolution 硬停 |
| meta 层只设了环境变量 BUNDLE | 须显式 CLI `--bundle` 与 `--layer` |
| refresh 写到错误 viz 路径 | 核对 CLI bundle 优先规则与末尾 `/` 剥离 — path-resolution |
| dry-run 当校验通过 | dry-run 只打印命令，不证明产物校验通过 |
| ERROR 被当 WARN 续跑 | 校验 ERROR 阻断；仅已证实治理元数据格式误报可转人工补核 |
| 缺 INDEX-GUIDE / 缺实体导航块仍硬补 | 分别转 docs-indexing / docs-build |
| 扫进 `.superpowers/` 或历史 superpowers 子树 | 会话路径契约排除；显式指定被排除目标亦停 |
| 旧版内联 JS viz 校验失败 | 获刷新授权后重建当前 JSON 格式产物 |
| 共享模块改了 docs-build/docs-link 挂了 | 查 [scripts.md](scripts.md) 调用方 |
| 浏览器回归缺 CDN/Playwright | 用显式套件 docs-okf-browser；见 scripts.md |
