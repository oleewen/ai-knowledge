# docs-tag 工作流

单文件分阶段执行；授权与停顿见 [gates.md](gates.md)。命令从仓库根运行，路径参数用引号包裹。

## 参数

| 参数 | 适用阶段 | 规则 |
| --- | --- | --- |
| `--file` | 全部 | 已存在的 overview Markdown |
| `--phase` | 全部 | Agent 用 `1-scan` / `1-write` / `2` / `3` / `excerpt` |
| `--keywords` | `1-scan`、`1-write`、本地 `1`/`all` | 空格分隔种子词 |
| `--ignores` | `1-scan`、本地 `1`/`all` | 空格分隔；与附录 `ignores` 合并剔除 |
| `--scan-dir` | 扫描 | 显式优先；默认从 `knowledge/overview/` 推断父级 `knowledge/`；无法推断则要求显式路径 |
| `--top-n` | 扫描 | 正整数，默认 30 |
| `--selected` | `1-write` | 逗号分隔关键词；可与 `--ignored` 二选一或同用；词内不含逗号 |
| `--ignored` | `1-write` | 逗号分隔忽略词；可与 `--selected` 二选一或同用；词内不含逗号 |

只收口当前阶段需要的参数。`2`、`3` 不依赖 scan-dir 或新传 keywords。

## 1 扫描与选择

```bash
python3 agent/skills/docs-tag/scripts/keyword_tag.py \
  --file "FILE" --phase 1-scan --keywords "计费" "结算" \
  --ignores "噪音词" --scan-dir "SCAN_DIR" --top-n 30
```

stdout 单个 JSON：`{"candidates":[{"term":"Invoice","count":3}]}`。只读，不写缓存；读取失败非零退出。展示编号、词和频次后请用户分到 **keywords** 和/或 **ignores**；勿默认代选。空候选先报告。调参见 [algorithm.md](algorithm.md)。

## 2 写入选词

```bash
python3 agent/skills/docs-tag/scripts/keyword_tag.py \
  --file "FILE" --phase 1-write --keywords "计费" "结算" \
  --selected "费用类型,Invoice"
```

`--selected` 与 `--ignored` 至少一类非空。提供的一类为**替换**：`--selected` → keywords = 种子 + 选中（稳定去重，种子优先）；`--ignored` → ignores 整表替换；未提供类保留。keywords 与 ignores 不得重叠。

结果：`## 附录` → `### 文档关键词` YAML（`keywords:`，有忽略词再写 `ignores:`）。旧 `<!-- spec-tags … -->` 仅兼容读，写入时迁移。核对词列表与用户选择、无关正文是否保留。

## 3 标记表行

```bash
python3 agent/skills/docs-tag/scripts/keyword_tag.py --file "FILE" --phase 2
```

须非空关键词附录。只处理「主标题 / 副标题」表；按副标题首个本地链接章节匹配（大小写不敏感，忽略 HTML 注释）。仅刷新副标题列 ✅。报告命中/未命中；无附录时提示先扫描选词，不代选或续跑。

## 4 刷新架构摘录

```bash
python3 agent/skills/docs-tag/scripts/keyword_tag.py --file "FILE" --phase 3
```

`excerpt` 等价。前置：`## 架构摘录` 及表头/分隔行；来源视角 H2 为 Markdown 链接标题。固定顺序：业务、产品、应用、技术、数据。仅副标题列带 ✅ 的行入选；摘录不含第三列。缺视角警告，缺摘录表失败。空集写 `<!-- excerpt:empty -->`，执行前核实是否符合意图。

## 5 当前单元收口

每阶段校核统计、范围与异常；摘要过 [受众 A/B](../../../modules/core/writing/contracts/audience.md#轻流程-ab含-okf)，只报关键词命中与产物变化。

`all` = 本文件完整流程授权：Agent 依次调非交互阶段，选词与异常处等待。未授权阶段及下一文件按 [轻流程动作](../../../modules/core/collaboration/contracts/light-flow.md) 等待。

本地兼容 `--phase 1` / `--phase all` 含终端输入；Agent **不**调用这两个交互入口。

## 写后默认表

| 动作 | 含义 |
| --- | --- |
| `C` | 当前 overview 闭合；可开下一文件 |
| `M` | 调参或改范围后重跑当前阶段 / 单元 |
| `S` | 跳过当前单元或剩余阶段 |
| `F` | 补齐已确认剩余 overview（仍逐文件预览，不代选词） |

无 `G`。加深分析用 `M` 调参或口述下一 phase。
