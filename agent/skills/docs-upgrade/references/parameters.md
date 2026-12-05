# docs-upgrade 参数

> 输入与选择顺序 SSOT。主线见 [workflow.md](workflow.md)；授权见 [gates.md](gates.md)。CLI 参数以 [docs-upgrade.sh](../scripts/docs-upgrade.sh) 的 `-h` 为准。

## 输入

| 输入 | 说明 |
| --- | --- |
| 工程根 | 须有可读 `.docsconfig`；脚本从 cwd 向上解析 `文档目录`、`仓库路径`、`DOC_DIR`、`KNOWLEDGE_TYPE` |
| meta | 默认读 `{文档目录}/knowledge-links.yaml` 唯一 `type: meta`；可用 `--meta-path PATH` 本次覆盖，不修改登记 |
| `--list-versions` | 只读列出 main 发布版本；同版本只列一行并取最新提交；推荐最高版本；不扫描、不写盘 |
| `--version VERSION` | 可选；指定 main 发布版本；不传时取最高版本 |
| `--mode incremental\|full` | 必选或在预览中确认；增量按版本差异，全量按目标发布快照全树 |
| `--batch BATCH` | `root` / `dir:<顶层目录>` / `global`；多内容批次 apply 必填 |
| `--dry-run` | 默认：只生成当前批清单，不写目标、备份或软链 |
| `--apply-scaffold` | 已确认当前批后：备份、新增骨架、根级 DESIGN 覆盖、实体映射交接；不自动重填正文或真实体 |

`--ref` 已移除。升级固定 main：有 origin 时 fetch 后只用 `origin/main`；无 origin 时只用本地 `main`；fetch 失败即停。meta 工作区未提交改动不参与升级。

登记 `path` 使用 `${WORK_SPACE}/…`；`--meta-path` 也可用本机路径。均按文件所属库配置展开并校验工作区边界；缺配置、旧格式或越界即停止。完整契约见 [knowledge-links 路径契约](../../../semantics/linking/federation.md#knowledge-links-路径契约)。`dir` 校验先于目录展开，见 [workflow.md](workflow.md#源解析)。

## 选择顺序

1. **版本**：`--list-versions` 后选目标版本；无显式选择时推荐最高版本，Skill 等用户确认。
2. **模式**：当前版本存在且目标更高时推荐增量；当前同版本推荐聚合增量；同版本无上一个不同版本基线、当前基线缺失或分叉时推荐全量。
3. **批次**：根文件先 `root`，之后 `dir:<顶层目录>`，最后 `global`。

## 边界

- 不接受指定路径/文件升级；路径参数按未知参数报错。
- 不支持降级；目标版本低于本库当前版本即停。
- 增量要求当前发布提交存在且为目标祖先；当前与目标同版本时，要求上一个不同版本发布提交存在且为目标祖先。
- 全量允许当前基线缺失/分叉，但仍禁止降级。
- 同版本增量聚合上一个不同版本到最新同版本发布的变化；同版本全量允许结构修复。
- 增量无差异时报告无操作，提示可选全量，不自动切换。
