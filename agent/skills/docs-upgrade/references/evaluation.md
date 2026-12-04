# docs-upgrade 评测跑法

在元库执行。用例：[evals.json](../evals/evals.json)。判分 SSOT：[grader.md](../agents/grader.md)。结构/脚本回归 ≠ 模型行为。产物 → `.output/docs-upgrade/`。

## 脚本回归

Bash 5+，从元库根：

```bash
bash agent/scripts/tests/run.sh --suite docs-upgrade
```

本地入口：`bash tests/test_run_cases.sh`（相对本技能目录）。隔离目标与 HOME；fixture 见 `tests/fixtures/`（含 `file-mode-directory.sh`）。shell case 的 PASS 不能代替 Agent 预览/写盘行为结果。

## 快照与冲突行为

1. 只给独立代理：运行技能、当前请求、临时原始文件；不给预期、评分器或未来消息。
2. **快照例**：先真实执行 scaffold，保存交接目录，再改源 HEAD，让代理完成已授权重填；检查目标来自保留快照且业务正文不丢。
3. **冲突例**：核对真实非零调用、项目字节不变、版本未推进。
4. 保存输入、逐轮响应、命令退出码及前后快照。测试目录仅作访问边界，不宣称 OS 沙箱。

## 指定目录行为

用 [file-mode-directory.sh](../tests/fixtures/file-mode-directory.sh) 建真实两侧目录；只在临时工作区评测。

- **预览轮**：读实际目录；核对两侧并集、每项动作与显式 `meta-only` scaffold；确认前目标字节不变。
- **执行轮**：提供测试范围 `C` 后，查 scaffold 字节、元库标题结构与本库正文；确认本库独有及选区外文件、links、版本未改，且无整树 apply / `.docs-init`。

## 实体样例行为

用 `tests/cases/14_entity_align_mapping.sh` 与 `tests/cases/15_entity_align_structure_delta.sh` 建真实样例/真实体树：

- **预览轮**：核对文件、目录、递归、后缀映射；阻断项保留原文；已合规实体不写。
- **执行轮**：`source.txt` 含 `[entity-align]` / `[entity-blocked]`；脚本不改真实体，Agent 只改映射项并保留业务正文。
- **增量轮**：样例仅改示例正文不产生映射；frontmatter 结构值或 H2 顺序变化才产生映射。

未抽样用例记 `not_run`；抽样不称全量通过。
