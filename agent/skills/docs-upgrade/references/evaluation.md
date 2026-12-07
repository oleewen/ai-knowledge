# docs-upgrade 评测跑法

在元库执行。用例：[evals.json](../evals/evals.json)。判分 SSOT：[grader.md](../agents/grader.md)。结构/脚本回归 ≠ 模型行为。产物 → `.output/docs-upgrade/`。

## 脚本回归

Bash 5+，从元库根：

```bash
bash agent/scripts/tests/run.sh --suite docs-upgrade
```

本地入口：`bash tests/test_run_cases.sh`（相对本技能目录）。隔离目标与 HOME。shell case 的 PASS 不能代替 Agent 预览/写盘行为结果。

## main 与版本行为

- 有效 Git 元库有 origin：fetch 后只读 `origin/main`；本地领先或脏工作区不进入来源。
- 无 origin：只读本地 `main`。
- `--list-versions` 去重列出一行版本，行内取最新同版本提交；默认推荐最高。
- `--version` 精确选择目标发布；`--ref` 必须报错。
- 增量缺 `DESIGN.version` 对应元库发布硬停；同版本请求增量硬停；全量允许 `DESIGN.version` 缺失或元库无该发布；目标低于当前版本统一拒绝。

## 全量与批量行为

- 增量只处理 `meta@DESIGN.version`→`meta@目标` 模板差分路径；同版本只准全量；全量按目标发布快照全树扫描。
- 根文件批次 `root`，目录批次 `dir:<顶层>`，最后 `global`。
- 多内容批次未传 `--batch` 必须报错；单内容批次可省略。
- 每批生成独立 `.docs-init/upgrade-*` 备份与交接；consumer 内容批提前路径收尾 + `--rewrite-agent-paths`；global 全树幂等兜底。
- 指定路径/文件参数必须报错，不得进入旧文件模式。

## 快照与冲突行为

1. 只给独立代理：运行技能、当前请求、临时原始文件；不给预期、评分器或未来消息。
2. **快照例**：先真实执行内容批 scaffold，保存交接目录，再改源 main 工作区，让代理完成已授权重填；检查目标来自保留发布快照且业务正文不丢。
3. **冲突例**：核对真实非零调用、项目字节不变、版本未推进。
4. 保存输入、逐轮响应、命令退出码及前后快照。测试目录仅作访问边界，不宣称 OS 沙箱。

## 实体样例行为

用 `tests/cases/14_entity_align_mapping.sh` 与 `tests/cases/15_entity_align_structure_delta.sh` 建真实样例/真实体树：

- **预览轮**：核对文件、目录、递归、同级非样例目录、后缀映射；非合规进 `实体样例对齐`，已合规进 `实体样例已合规` 且不写；同级目录已命中真实体时，缺失样例进 `跳过` 而非 `新增骨架`；阻断项保留原文。
- **执行轮**：`source.txt` 含 `[entity-align]` / `[entity-compliant]` / `[entity-blocked]`；脚本不改真实体，Agent 只改非合规映射项并保留业务正文。
- **增量轮**：样例仅改示例正文不产生映射；frontmatter 结构值或 H2 顺序变化才产生映射。

未抽样用例记 `not_run`；抽样不称全量通过。

## 需求包样例行为

用 `tests/cases/19_requirement_package_align.sh` 建应用槽位样例、真实需求包与通用 meta 示例：

- **预览轮**：应用槽位 `REQUIREMENT-EXAMPLE` 优先；真实包 `README.md`、`index.md`、阶段索引及已存在 PRD/ASD/TDD 产生 `需求包样例对齐/已合规`；通用 `requirements/REQUIREMENT-EXAMPLE` 进 `跳过`，不补骨架。
- **执行轮**：`source.txt` 含 `[requirement-align]` / `[requirement-compliant]` / `[requirement-blocked]`；脚本不改真实包，Agent 只迁移结构并保留业务正文。
- **边界**：样例无 H2-H6 时真实文档整文件胜出；系统层不自动创建 DSD 正文。
- **事实门禁**：纯结构迁移须有 diff 证明并记 `NOT_APPLICABLE`；正文语义变化必须阻断到冲突闭合并重扫快照。
