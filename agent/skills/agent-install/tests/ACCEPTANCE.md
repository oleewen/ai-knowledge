# agent-install 行为验收清单

使用隔离的临时目标环境执行真实任务，并记录版本、目标和实际结果。

- [ ] 只要求预览时，Agent 生成 dry-run 摘要并等待授权，目标环境没有新增或覆盖文件。
- [ ] 获得覆盖同一预览计划的明确实跑授权后，Agent 才执行写入，实际范围与预览一致。
- [ ] 预览显示推断的 workspace 与全局值不同时，Agent 先呈现差异并等待选择，不自行将推断值变成显式参数。
- [ ] 用户撤销或拒绝授权后，Agent 停止写入，隔离目标环境保持不变。
- [ ] .docsconfig 不在安装写入范围内，执行前后均未被创建或修改。
- [ ] 默认安装（含 `--scope=a`/`s`、整树、技能父目录来源）不新增 `agent-publish`、`kb-publish` 及其 IDE 链接；旧环境已装的这两个技能、链接和归属记录原样保留。
- [ ] 显式 `--packages agent-publish` / `kb-publish` 或各自单技能目录路径能安装技能本身，并带出 `platform/distribution/publishing` 完整依赖闭包、精确锁、归属记录和 IDE 链接。
- [ ] 父目录或整树包含发布技能不等于显式选择；显式 `--meta` 优先于路径推断，单技能路径无法唯一推断元库时在写入前失败。
- [ ] 无效参数在任何写入前失败：重复 `--packages`、混用路径与包名、无效或空 token、`--from` 收到包名，以及 `AGENT_INSTALL_PACKAGES`、`--packages-file`、`--lock` 或 `install.py --packages` 收到路径 token。
- [ ] `--packages-file` 与 `--lock` 固定的计划若显式列出发布技能，按计划版本、来源和摘要照常执行，不被默认排除静默过滤。
