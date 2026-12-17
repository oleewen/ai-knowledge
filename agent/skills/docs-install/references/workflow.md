# docs-install 工作流

主线与脚本调用 SSOT。授权停点见 [gates.md](gates.md)；参数见 [parameters.md](parameters.md)。

## 主线

1. **补参**：收口 target、scope；knowledge 再定 meta/type/mode。沿用已明确输入，缺项按 parameters。
2. **前置检查**（见下节）：环境、目标、Agent 路径；knowledge 另查源层、remote、`WORK_SPACE`、建联路径契约。
3. **预览**：同一参数集加 `--dry-run`；仅退出码 0 称预览通过。
4. **授权**：对照 [gates.md](gates.md)；获覆盖本计划的实跑 `C` 后去掉 `--dry-run`。
5. **校核**：按「产物校核」验收；失败即停并报告阶段、已写范围、备份（见 gates 失败边界）。

用户要保留正文 → 停在预览，转 docs-upgrade（见 [anti-patterns](anti-patterns.md)）。

## 执行前

- **环境**：Bash 5+、Python 3、Git。技能须在完整 Agent 树（复用 `scripts/docs-core.sh`）。knowledge 路径改写与 README 注记需 Perl；缺则写入前停止。config 不要求 Perl。
- **目标**：`--target` = 工程根下文档子目录；工程根缺失须确认 `-r`。源与目标不能重叠。
- **Agent 路径**：已有有效 `AGENT_ROOT`+`AGENT_DIR` 则保留；否则探测 `.agents` / `.cursor` / `.codex` / `.claude` / `.trae` / `.kiro`。`AGENT_ROOT` 是父目录，不能直接指实体树；全无则先解决 Agent 前置。
- **knowledge**：源层目录存在；源 Git remote 可读；`WORK_SPACE` 覆盖源仓与目标工程；已有建联须过 [路径契约](../../../modules/knowledge/ontology/model/contracts/governance.md)。

已安装技能调用 knowledge 时按 parameters 显式 `--meta`；config 不依赖元库。

## 脚本调用

```bash
# 元库根预览应用库
bash agent/skills/docs-install/scripts/docs-install.sh --target /workspace/app/docs --dry-run

# 安装树调用，显式元库
bash ~/.agents/skills/docs-install/scripts/docs-install.sh \
  --meta /workspace/ai-knowledge --target /workspace/my-system/docs --type system --dry-run

# 仅重建路径配置
bash ~/.agents/skills/docs-install/scripts/docs-install.sh \
  --scope config --target /workspace/app/docs --dry-run
```

更多示例见 [parameters.md](parameters.md#示例)。

## 预览与执行要点

- 预览展示：模板源、目标、配置键、备份与建联影响。非空目标即使未传 `--force`，预览也可展示备份/重置计划——**不**等于允许实跑，也**不**表示环境变量生效。
- 无 `--force` 的非空目标实跑会在写入前拒绝（gates）。
- 参数或目标状态实质变化 → 重新预览。
- 路径改写或 README 注记失败返回非零时，可能已复制模板/写配置/登记 meta/建链 → 保留事实与备份，不自动回滚或重复重装。

## 产物校核

| 范围 | 核对 |
| --- | --- |
| config | 仅工程根 `.docsconfig` 被重写；路径键与 `AGENT_*` 正确；不写 `KNOWLEDGE_TYPE`；不建文档目录/软链、不改正文 |
| knowledge | 模板符合层级与模式；`.docsconfig` 含对应 `KNOWLEDGE_TYPE`；已有关系保留；安装源更新为一条 `type:meta` |
| DESIGN.md | 源有根级则整文件同步（central 亦含）；源无则不造。语义真源仍为 knowledge-governance |
| Agent 引用 | 非 meta：`DOC_DIR/.agents` → `$AGENT_ROOT/$AGENT_DIR`；裸 `agent/` 等按深度改相对 `.agents/`。meta：不建链，以含 `agent/` 的仓根为锚。不改 IDE 段 |

只在 `--target` 同步文档；工程根 `.docsconfig` 与备份是配套写入。不向目标安装 `docs-link.sh` / `link-config.sh`。

## 双轨装机（短）

先核实可用 Agent 树与 `WORK_SPACE`。缺失 → 先获授权跑 [agent-install](../../agent-install/SKILL.md)，再本技能；已有前置可直接初始化。`bootstrap.sh` both：先 Agent 后知识库，Agent 失败即停。单选 docs 不补装 Agent。仅初始化知识库的授权 ≠ 改全局 Agent 环境。bootstrap `--meta` 复用已有元库，不克隆/更新/清理它；未指定时 docs/both 将克隆保留到 `WORK_SPACE/ai-knowledge`（目录已存在则停，须显式 `--meta`）。

## 联邦元数据（停点摘要）

knowledge 在模板写入前取与 docs-link 相同的文档根锁；锁冲突或清单指纹变化 → 停止。重装原位保留已有清单（含 dependency）；`governance/`（含旧操作历史）随备份清空，不原位保留。安装前后与 meta 写前核对同一清单指纹。不写、不续办 DOC_DIR 操作记录。细则授权见 [gates.md](gates.md)。
