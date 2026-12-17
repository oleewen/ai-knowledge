# docs-agent 工作流

主线：参数收口 → Index 解析 → 当前单元澄清 → 生成 → 烤干 → 校验。门禁见 [gates.md](gates.md)。

## 参数

| 参数 | 值 | 说明 |
| --- | --- | --- |
| `output` | `readme` / `agents` / `both` | 目标入口；默认 `both` |
| `mode` | `create` / `update` | 初始化或合并；默认 `update` |
| 写入策略 | `merge` / `overwrite` | 与 `mode` 不一致时先停下确认 |
| 当前单元 | `README.md` / `AGENTS.md` | 默认 README；`output=agents` 时从 AGENTS 开始 |

用户已明确参数时不重复询问。未收口前不写入。

## 1. 解析 Index

按 [execution-spec.md](execution-spec.md) 查找并记录落盘 `INDEX-GUIDE.md` 相对路径。仓库根优先，其次文档目录。缺失 → 停并提示 `/docs-indexing`。

## 2. 最小阅读

以 Index 为地图，仅打开当前入口需要的 §1、§2、§7 及明确点名路径。README 目录树只取 Index §2；AGENTS 不复制 Index §3 接口表。分工见 [three-file-spec.md](three-file-spec.md)。

## 3. 处理当前单元

1. 输出公共六项澄清、写入策略与 Index 锚点（当前阶段：意图澄清）。
2. 获写前 `C` 后按对应模板生成；`update` 合并有效正文与命令。
3. 烤干：按 [quality-checklist.md](quality-checklist.md) 与 [共享受众](../../../modules/core/writing/contracts/audience.md) 检查。
4. 从已加载技能目录跑校验脚本（见下）；两文件均完成后才用 `both` 查重复度。
5. 当前单元收敛后等待 `C/M/G/S/F`；仅用户推进才开下一单元。

## 写后默认表

| 动作 | 含义 |
| --- | --- |
| `C` | 当前单元闭合；`both` 时可开下一文件 |
| `M` | 按反馈修订当前文件 |
| `G` | 深烤当前文件 |
| `S` | 精简当前文件（链 simplify 原则） |
| `F` | 结束本技能回合（不等于剩余意图已批） |

## 4. 校验

```bash
bash "$SKILL_DIR/scripts/validate-guide.sh" --root <repo> --output readme
```

默认报告警告并以错误数为退出码；警告也当失败时加 `--strict`。`SKILL_DIR` = 当前已加载技能绝对目录；`--output` 可为 readme/agents/both（默认 both）。单文件校验不要求另一文件存在。
