# docs-upgrade 排障

症状 → 处置。误用假设见 [anti-patterns.md](anti-patterns.md)。

| 症状 | 检查与处置 |
| --- | --- |
| 报缺失 `.docsconfig` | 先 `/docs-install` 或修好配置；升级不猜工程根 |
| 有 origin 但 fetch main 失败 | 停止；不要回退陈旧本地 main；检查网络与 origin |
| `--ref` 报错 | 预期；升级固定 main，改用 `--version` 选择发布版本 |
| 元库工作区有未提交改动 | 预期可继续；警告后只读发布 commit，脏文件不进入来源 |
| `meta.dir` 与 `KNOWLEDGE_TYPE` 不一致 | 报告两者并停止；修登记或改用匹配的 `--meta-path` |
| 找不到 DESIGN.version / 目标发布提交 | 检查 main 的 `docs-publish: version`；增量缺发布不降级全量 |
| 目标版本低于当前版本 | 停止；不支持降级 |
| 同版本仍请求增量 | 硬停「同版本禁止增量」；改用 `full` |
| 增量无差异 | 报告无操作；可选全量修复，不自动切换 |
| 多内容批次但未传 `--batch` | 按预览列出 `root` / `dir:<顶层>` 后显式选择 |
| 某批失败 | 停止剩余批次；保留已完成写入，修复后从失败批继续；不推进版本 |
| 备份失败、目标未写 | 查 `.docs-init` 权限与磁盘；修复后重新预览 |
| 路径类型冲突（文件↔目录） | 预览/实跑非零；先定迁移方案再预览 |
| scaffold 后 version 未变 | 预期；全部批次 + global + A/B 后才推进 |
| 重填后仍见裸 `agent/` 路径 | consumer：确认已跑 `--rewrite-agent-paths --batch`；再跑 `global` 全树兜底。meta：仅 `global` |
| meta 上 `--rewrite-agent-paths` 报错 | 预期硬错；meta 不做内容批路径提前 |
| `--check-compat` 报未闭环 | 可作诊断继续修模板/实体；过渡期推进不依赖旧基线 assessment（见 upgrade-model §7） |
| `实体样例对齐` 为空但存在同级非样例目录 | 先看 `实体样例已合规`；已合规不写。若仍空且真实体不合规，核对样例结构签名、同父目录递归与 `TYPE-` 前缀匹配 |
| 同级 `BSD-CHARGING/` 未被样例升级 | `BSD-EXAMPLE/` 应递归匹配 `BSD-CHARGING/` 下实体；已合规进 `实体样例已合规`，非合规才进 `实体样例对齐` |
| 同级已有真实体，却仍新增 `*-EXAMPLE*` 骨架 | 缺失示例抑制应先复用实体映射结果；同级非样例目录已命中真实体时，样例文件应进 `跳过`，不得补骨架 |
| `实体迁移阻断` 出现 ID/title/YAML/候选歧义 | 保留原文；修身份、标题或样例命名后重新预览 |
| 已有 `source.txt` 但真实体未变 | 预期：脚本只交接映射。Agent 须按 Profile 迁移规则写盘 |
| 需求包样例已映射但文件未变 | 预期：脚本只产映射。Agent 按 [需求包 Profile 迁移](merge-rules.md#52-需求包-profile-迁移agent) 写包与阶段索引；样例无 H2-H6 的 PRD/ASD/TDD 保持本库 |
| 通用 `requirements/REQUIREMENT-EXAMPLE` 仍被补骨架 | 检查应用槽位样例是否被识别；已有真实 `REQUIREMENT-*` 包时通用示例应进 `跳过` |
| 多个应用槽位需求包样例 | 报 `需求包迁移阻断`；不得猜选，先收敛唯一样例来源 |
