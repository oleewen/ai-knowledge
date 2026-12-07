# docs-okf 工作流

本技能只处理已有 bundle 的治理元数据和校验，不生成目录入口专用产物或可视化。

## 路径解析

先解析目标工程配置。`BUNDLE` 可预设为所选路径，空值使用配置默认：

```bash
source "${DOC_DIR}/${AGENT_DIR}/skills/docs-okf/scripts/resolve-okf-paths.sh"
resolve_okf_target "${BUNDLE:-}"
export DOCS_OKF_REPO_ABS="$repo_abs"
export PYTHONDONTWRITEBYTECODE=1
cd "$repo_abs"
```

`KNOWLEDGE_TYPE=meta` 必须显式传 `--bundle` 与 `--layer`。

## refresh

`refresh` 按序执行：

| 步骤 | 行为 |
| --- | --- |
| `inject_frontmatter.py` | 为 README、DESIGN、视角元数据等治理文档注入 frontmatter；已有 frontmatter、保留名和实体跳过 |
| `okf-validate.sh` | 运行统一结构、身份、关系、引用与联邦校验 |

```bash
"$BASH" "$OKF_SCRIPTS/okf-indexing.sh" --bundle "$BUNDLE" \
  ${LAYER:+--layer "$LAYER"} ${CONSUMER_ROOT:+--consumer-root "$CONSUMER_ROOT"}
```

`dry-run` 只打印上述命令，不写盘、不证明校验通过。任一步非零退出即停止；已写 frontmatter 不回滚。

## validate

`validate` 只读，不生成或修复 frontmatter。失败时保留原始诊断，按 [gates.md](gates.md) 分流。

```bash
"$BASH" "$OKF_SCRIPTS/okf-validate.sh" --bundle "$BUNDLE" \
  ${LAYER:+--layer "$LAYER"} ${CONSUMER_ROOT:+--consumer-root "$CONSUMER_ROOT"}
```

统一核心覆盖 frontmatter、类型/身份、关系、本地引用、跨层 HTTP 与联邦范围。事实真实性不由静态校验推断；报告不输出 `facts` 域或 `facts.review`。工具未覆盖的断言记为未执行；有 `FAIL`、`UNVERIFIED` 或 `NOT_RUN` 时不得宣称全量合规。

## 失败与结果

- 缺 `INDEX-GUIDE.md` 九章骨架交 `docs-indexing`；缺第四章 `docs-build:entity-index` 标记块交 `docs-build`。本技能不补造两者。
- 摘要说明 bundle、frontmatter 是否写入、实际校验结果、人工补核及实体导航块状态；dry-run 标「仅预览」。
- 外库不可读可报告「本地通过、跨库待核实」；仅覆盖实际读取范围，不宣称全联邦完整。
- 旧目录产物若仍存在，按普通保留文件处理：不生成、不刷新、不做产物一致性校验。
