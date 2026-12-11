---
type: Knowledge Governance
title: OKF 文件级索引规范
description: docs-okf 的文件分类、SQLite 索引、实体图、校验、trust-v2 与查询契约。
tags: [docs-okf, governance, shared-spec]
timestamp: "2026-12-06T00:00:00+08:00"
---
<!-- markdownlint-disable-next-line MD025 -->
# OKF 文件级索引规范

> **兼容状态**：本规范描述 legacy/reference `docs-okf` 的文件级索引契约。兼容窗口内的新权威为 [`docs-ontology`](../../skills/docs-ontology/SKILL.md)；只允许安全、缺陷、阻塞修复与兼容性抽取，禁止新增功能。`refresh`、`validate`、`build`、`search`、`entity`、`neighbors`、`path`、`stats` 均按 legacy 解释。
>
> **职责**：`docs-okf` 索引能力的文件分类、SQLite schema、节点身份、图查询、校验门禁、信任分、检索排序与 legacy 命令契约。
> **边界**：九字段 Profile 与文件分型语义见 [OKF 共享规范](okf.md)；关系动词见 [关系模型](relations.md)；联邦登记见 [引用规范](../linking/federation.md)；统一校验见 [知识统一校验契约](../quality/validation.md)。本规范不生成 OKF bundle，也不替代这些语义真源。

## 1. 产物与边界

`docs-okf` 的 build 包装层 `okf-build.sh` 构建**可重建的派生索引**，随后同步 `INDEX-GUIDE.md` 的 `okf` 佐证块与根 `AGENTS.md` 的 docs-okf 优先规则块。内部 `okf-index build` 仍只写 SQLite。Markdown 是事实源，SQLite 只服务检索、实体查询、邻域与路径查询。索引固定写入：

```text
{DOC_DIR}/.knowledge-index/knowledge.sqlite3
```

`.knowledge-index/.gitignore` 固定为 `*`，目录不进入版本控制。构建先写同目录临时库，校验必需表且文档数非零后原子替换；失败保留旧索引。

本能力**不生成** OKF bundle、`index.md`、`log.md`、`viz.html`、bundle 元数据或目录入口专用产物。refresh / validate 与索引查询统一由 [docs-okf](../../skills/docs-okf/SKILL.md) 承载；知识索引指南路由到 [docs-indexing](../../skills/docs-indexing/SKILL.md)。

## 2. 文件分类

扫描 `{DOC_DIR}` 下所有可读 UTF-8 Markdown；跳过软链、隐藏路径和 `.knowledge-index`。先按 [OKF 共享规范 §2](okf.md#2-实体概念-profilefrontmatter9-必填--extensions) 判断九字段 Profile，再给索引分类：

| 类别 | 判定 | 文档索引 | 实体图 |
| --- | --- | --- | --- |
| 九字段实体 | `knowledge/` 下，非空 `type` 且九字段齐全 | 进入 `documents` 与 FTS | 进入 `entities`、`relations`，可计算 trust |
| 普通 concept | 非空 `type`，但不满足九字段实体条件 | 进入 `documents` 与 FTS | 不进入实体图 |
| 非 concept | 无 `type`；frontmatter 无效时也归此类 | 进入 `documents` 与 FTS，记录 warning | 不进入实体图 |

索引分类不等于正式校验结论。无效 YAML 不得静默升级为 concept；缺少实体身份时保留 `UNVERIFIED`，不得猜测。

## 3. SQLite 职责

| 表 | 职责 |
| --- | --- |
| `documents` | 每个可读 Markdown 一行；保存路径、层、类别、`type`、标题、描述、tags、正文、哈希和 mtime |
| `documents_fts` | FTS5 external-content 全文表，内容来自 `documents`，对标题、描述、正文建 trigram 索引 |
| `entities` | 实体图节点；含九字段实体、已读联邦节点与未解析目标占位节点，并持久化本地 frontmatter `timestamp` 供 freshness 计算 |
| `relations` | 只存显式实体关系声明；保留 source、verb、target、section、status 与 origin |
| `federation` | 存 `knowledge-links.yaml` 等解析出的 parent / child / dependency 登记及可读状态 |
| `meta` | 存 schema 版本、`ai-knowledge/trust-v2` 公式标识、构建时间和源层 |

所有表均为派生物，可删除后重建。不得把 SQLite 行反写 Markdown，也不得把 `federation` 登记自动推导成未声明的实体关系边。

## 4. 节点键与显示身份

| 字段 | 规则 |
| --- | --- |
| `node_key` | 图与关系主键。本地节点固定 `layer:path`；已读外部节点用 `external:layer:path`，未解析目标用 `external:<source-layer>:<target-id>` |
| `id` | 用户可见局部身份；同一 `id` 可在不同路径合法存在，不能作全局主键 |
| `full_id` | 可选完整身份；仅在实际可确定并登记时写入 |
| `identity_status` | 身份解析结果；无法唯一确认时为 `UNVERIFIED` |

身份查找顺序为 `node_key`、`full_id`、`id`。命中多个候选即歧义，必须报告并停止猜测。关系目标未解析时仍保留占位节点和边，不得为得到干净图而丢弃。

## 5. 实体图与联邦

图只接收九字段实体的**显式关系**，不根据反向关系名、正文相似性或目录结构补边。默认加载当前库及已登记的 parent / dependency 范围，不递归展开 child；外库不可读、身份不唯一或目标不可解析时保留 `UNVERIFIED`。已解析的联邦目标可参与显式关系定位，`federation` 表只记录登记事实与状态。

邻域查询默认 1 跳，允许 1–3 跳；`--direction` 取 `in`、`out`、`both`，默认 `both`。遍历必须用已访问节点和已见边集合去环。`path` 沿正向显式边搜索，同样限制 1–3 跳并去环。

## 6. 全文检索与排序

`documents_fts` 使用 FTS5 external-content 表并采用 `trigram` tokenizer。查询先按空白拆 token：全部 token 长度为 3 个及以上 Unicode 字符时走 FTS5 / BM25；任一 token 为 1–2 字符时，整条查询回退到参数化、转义后的 `LIKE` 扫描标题、描述与正文，并同时匹配完整查询与各 token。`LIKE` 必须转义 `%`、`_` 与反斜杠。

结果排序固定为：精确 `id` > 精确 `title` > 精确 tag > `title` 前缀 > FTS/BM25 或回退 LIKE 的词法命中。同分按路径稳定排序，再应用 `--limit`。默认返回约 160 字片段；`--full` 返回完整正文片段字段。

## 7. 校验门禁

`validate` 同时运行本地 `docs-okf` 与官方 OKF validator，二者均须通过。

| 情况 | 结果 |
| --- | --- |
| 本地 docs-okf error / 非零退出 | 失败，退出 1 |
| 官方 validator `errors > 0` | 阻断，退出 1；不因子进程退出 0 改判通过 |
| 官方 warning `W120`、`W125` 且无 error | 记录为非阻断 warning，可退出 0 |
| 官方 validator 缺失或未运行，本地通过 | `NOT_RUN`，退出 2；不得宣称通过 |
| docs-ontology SHACL 校验（全五视角） | 有违例 → 阻断；单视角运行时未覆盖视角记 `NOT_RUN` |
| 本地失败且官方缺失或未运行 | 失败，退出 1；本地失败优先 |

官方 validator 解析顺序：`--official-validator`、`OKF_VALIDATE_PY`、Agent 树内受支持路径。只认 JSON 的 `ok` / `status` / error 计数，不把子进程退出码单独当结论。

本仓同时用 `docs-ontology`（入口 `agent/scripts/tools/validate-ontology.sh`）把约束派生为 SHACL shapes 并跑 pyshacl：逐视角覆盖 `business/product/application/technical/data`；`forbidden` 经 `sh:not` 拦截，`cardinality` 经 `sh:maxCount`，跨层回写禁则经 SHACL SPARQL；`upper_no_lower_entity`（正文点名下层）留文本层。

## 8. trust-v2

只对九字段实体计算 `ai-knowledge/trust-v2`。权重固定：

| 维度 | 权重 |
| --- | ---: |
| identity | 30 |
| relations | 25 |
| references | 25 |
| freshness | 20 |

状态映射：`PASS` 得该项满分；`UNVERIFIED`、`NOT_RUN`、`FAIL` 得 0；`NOT_APPLICABLE`、`LAYER_CROSS` 从分子与分母同时剔除后重算。关系类多值状态按 `FAIL` > `UNVERIFIED` > `NOT_RUN` > `PASS` 聚合。freshness 按时间戳距今天数取 `<=90=1`、`<=180=2/3`、`<=365=1/3`、`>365=0`；缺失或不可解析记 `NOT_RUN=0`。百分比四舍五入为整数并夹取到 0–100。

任一维度 `FAIL` 时标签强制 `low`，数值分不归零。`official_trust_tier=unverified` 时，分数上限 79，标签最高 `medium`。最终区间：`0–49=low`、`50–79=medium`、`80–100=high`；`FAIL` 的强制 `low` 覆盖数值区间。事实不进入 trust 分数；写入前冲突门禁见 [写入即事实与冲突门禁](../../protocols/quality/write-as-fact.md)。

缺少 references 或官方验证证据时应记 `NOT_RUN` / `unverified`，不得伪造 `PASS`。本地九字段实体的 frontmatter `timestamp` 必须扫描并持久化到 `entities`，CLI 计算 freshness 时使用该值；缺失或不可解析仍记 `NOT_RUN=0`。当前 CLI 固定 `references=NOT_RUN`、`official_trust_tier=unverified`，因此 evidence 不完整时可用分来自 identity、relations 与 freshness；API 等身份 `UNVERIFIED` 的实体仍按实际状态计算，不得因时间戳存在而升级身份。普通 concept 与非 concept 不输出实体 trust。兼容窗口内公式实现唯一真源为 `agent/scripts/tools/knowledge_validation/trust_v2.py`；docs-okf 的 `okf_index/trust.py` 只做兼容重导出。

历史 `trust-v1` 报告只读保留，不用新权重重算历史结论；新结果只使用 `trust-v2`。

## 9. CLI 命令契约（legacy）

> 本表全部命令在兼容窗口内为 legacy/reference；新实现与新能力进入 docs-ontology。

| 命令 | 职责 |
| --- | --- |
| `build` | 内部入口；扫描 Markdown、构建实体图并原子写入 SQLite，不同步外部契约块 |
| `okf-build.sh` | 用户 build 入口；构建 SQLite 后同步 `INDEX-GUIDE` 的 `okf` 佐证块与根 `AGENTS.md` 优先规则 |
| `search` | 身份、tag、标题与全文检索，返回排序结果 |
| `entity` | 按 `node_key` / `full_id` / `id` 查看实体、关系与 trust |
| `neighbors` | 查询 1–3 跳入边、出边或双向邻域 |
| `path` | 查询两个身份之间的正向显式路径 |
| `stats` | 报告 documents、concepts、entities、edges 计数 |
| `validate` | 运行本地与官方校验；对外由 docs-okf 承载 |

docs-dir 默认取 `.docsconfig` 的 `DOC_DIR`；可选 `--docs-dir` 必须是仓库相对路径。`KNOWLEDGE_TYPE=meta` 不要求 `--layer`，逻辑层取 docs-dir 末级目录名并限定为四个合法层。不支持 `BUNDLE`、`DOCS_DIR` 等环境变量覆盖。

trust 是 `search` / `entity` 结果字段，不是独立命令。选项、默认值和适用命令见 [parameters.md](../../skills/docs-okf/references/parameters.md)；执行主线见 [workflow.md](../../skills/docs-okf/references/workflow.md)；失败停点见 [gates.md](../../skills/docs-okf/references/gates.md)。`--json` 输出一个稳定 JSON 对象且不含 ANSI 控制码。

## 10. build 双索引佐证

`okf-build.sh` 在 SQLite 原子替换成功后执行：

1. 检查目标层 `INDEX-GUIDE.md`、其“索引边界”段和实体导航块；缺失则硬停。
2. 对照各视角 `README.md` 实体台账和本地 OKF 实体 ID；差异记 `WARN`，不阻断。
3. 在 `INDEX-GUIDE.md` 的“索引边界”段维护 `<!-- okf:begin -->` 到 `<!-- okf:end -->` 的状态块。
4. 在根 `AGENTS.md` 的“工作约定”段中，紧随 `OKF RAG` 条目维护 `<!-- docs-okf:agents:begin -->` 到 `<!-- docs-okf:agents:end -->` 的优先规则块；文件缺失或标记异常只记 `WARN` 并跳过。

`INDEX-GUIDE.md` 负责目录、范围与所有权；`okf` 状态块提供派生索引统计与实体台账佐证；Markdown 始终是事实源。
