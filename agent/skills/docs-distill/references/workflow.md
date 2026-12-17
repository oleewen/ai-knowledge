# docs-distill 工作流

主线：参数向导 → 写前澄清 → 全量比对 → 预览或写入 → 烤干。门禁见 [gates.md](gates.md)。

## 参数与路径

| 参数 | 要求 |
| --- | --- |
| `DOC_DIR` / `--doc-dir` | 实际文档相对目录；显式 → 环境变量 → 目标 `.docsconfig` |
| `KNOWLEDGE_TYPE` / `--layer` | system / solution / company；同上解析顺序 |
| `--name` | 当前边源名称；单一安全标识 |
| `--dry-run` | 三分区预览；不写 overview |
| 当前单元 | 一个 `{NAME}-overview.md`，一次全量范围 |

源路径：`{DOC_DIR}/{下层}-slots/{下层}-{NAME}/`；目标：`{DOC_DIR}/knowledge/overview/{NAME}-overview.md`。边：system ← application、solution ← system、company ← solution。

兼容：知识层缺失或为 meta 且文档目录恰为标准层名时沿用该层；自定义目录必须给有效知识层。拒绝绝对/爬层/越出目标仓的 DOC_DIR；目标 overview 不得越出文档根；目标软链与非普通文件报冲突。联邦源槽位软链属正常输入。

前置：槽位已挂载、非空、根有 `README.md`；目标层有 `NAME-overview.md` 模板。缺任一项就停。

## 执行顺序

1. 收口参数、目标状态（新建/更新）和写入模式。
2. 读 [scope-clarity.md](scope-clarity.md) 落盘契约；输出职责/粒度摘要。缺失/模糊/冲突 → 硬停，先落盘决策。
3. 正式写入输出公共六项与追加字段；参数与契约齐备的明确 dry-run 直接预览。
4. 运行脚本校验路径；脚本不写正文或日志。
5. 全量读槽位 knowledge 与 SDD，读目标 overview 与同层表行；按共享门禁单列 HARD/SEMANTIC/POSSIBLE 冲突分区。来源版本在会话预览核对 — [知识证据](../../../modules/knowledge/instance/contracts/okf.md#来源核对)。
6. 按 [overview 共用语义](../../../modules/knowledge/instance/contracts/overview.md#第三列增量语义) 判定覆盖与删除；按 [federation-spec.md](federation-spec.md#第三列规则) 全量写入；无契约证据行写 `—`。
7. `--dry-run` 输出「将写入 / 跳过 / 无命中 / 冲突门禁」；正式写入仅在 `facts.conflict_check: PASS` 且快照重读通过后按 [原子性](gates.md#原子性) 更新第三列。新建同步替换文件名和标题。
8. 按 [quality-checklist.md](quality-checklist.md) 烤干；通过后停等动作。

## 写后默认表

| 动作 | 含义 |
| --- | --- |
| `C` | 当前单元闭合；可开下一源/边 |
| `M` | 按反馈修订当前 overview |
| `G` | 深烤当前单元 |
| `S` | 精简当前单元（链 simplify 原则） |
| `F` | 结束本技能回合（不等于剩余意图已批） |

单个 overview（含 dry-run）默认必须烤干；实际冲突、范围变化或影响未明的替换须升级深烤。职责/粒度未闭合时不得用 dry-run 绕过。

## 脚本 I/O

```bash
bash "$SKILL_DIR/scripts/run-docs-distill.sh" \
  --root /path/to/repo --doc-dir docs --layer system --name billing-appeal --dry-run
```

`SKILL_DIR` = 已加载技能绝对目录；需 Bash 5+ 与共享配置库。成功输出实际目录、知识层、边路径、目标状态和 `dry_run`；失败非零。脚本只校验，不写 overview、证据或 `DISTILL-LOG`。
