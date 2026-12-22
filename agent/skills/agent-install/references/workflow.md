# agent-install 工作流

主线步骤与脚本调用的 SSOT。授权停点见 [gates.md](gates.md)；参数真源见 [parameters.md](parameters.md)。

## 主线

1. **补参**：沿用用户已给参数；缺口按 parameters 补齐。用 Bash 5+。装元库分类时须 `--meta`；外部源用 `--from`（含 skill 的 `cli:` 依赖）。平台链接规则见 [平台适配](parameters.md#平台适配)。
2. **预览**：带 `--dry-run` 跑安装器，按下方「预览摘要」核对。仅预览请求到此结束。
3. **授权**：对照 [gates.md](gates.md) 核实实跑 `C` 覆盖同一计划；`WORK_SPACE` 推断冲突须用户选择后再显式传 `--workspace`。
4. **实跑**：去掉 `--dry-run` 执行同一计划。失败即停，见 [失败边界](gates.md#失败边界)。
5. **校核**：按下方「产物校核」验收；区分「预览完成」与「已安装」。通过受众 A/B 后交付。

双轨装机：先完成本技能实体树与 `WORK_SPACE`，再 `kb-install`。仓根 `bootstrap.sh` 选 both 时先调本脚本。已有元库可用 `--meta PATH`。仅配置 IDE 且已给 workspace 时，无须初始化知识库。

## 脚本调用

包级安装（只新增或复现，已装包会拒绝）：

```bash
python3 -B agent/skills/agent-install/scripts/install.py preview \
  --source "$CATALOG" --store "$STORE" --packages a
```

旧入口套件仍用 Bash 5+ 调用：

```bash
bash agent/skills/agent-install/scripts/agent-install.sh \
  --scope=a --target "$HOME" --agents=codex \
  --workspace "$HOME/workspaces" --dry-run
```

## 预览摘要

| 项 | 应展示 |
| --- | --- |
| 来源与选择 | 元库绝对路径、scope、IDE 列表；显式 `--packages` 时逐包列出精确版本、来源、目标路径、清单摘要和运行制品摘要 |
| 实体树 | `$HOME/.agents` 下选中资源、覆盖方式、同一源类别根陈旧项及[安装过滤](parameters.md#安装过滤)清理范围 |
| 链接 | target 下各 IDE 目录及链接目标（含所选分类内已有第三方资源）；同名冲突备份计划 |
| 工作区 | 最终 `WORK_SPACE`、显式或推断来源；冲突时列旧值/候选并待选择 |
| 状态 | 仅预览 / 等待实跑授权 / 当前授权已覆盖计划 |

dry-run 不改文件树；输出计划 ≠ 已安装。首次与更新都须说明本次 scope 的链接范围。包计划被固定后，执行直接消费该计划；预览后清单或制品变化、锁失配均须在目标写入前失败。显式更新才重新求解并预览。

## 失败事务

安装归属记录或平台发现入口写入失败时，整批恢复包文件、锁、归属记录、发现入口和 IDE 链接。非正常退出不自动冒充成功；按保留的 `.agent-install`/事务备份核对后恢复。

## 产物校核

实跑后检查：

- 选中资源在实体树；IDE 链接指向对应实体（POSIX 符号链接 / Windows junction·硬链接）；未选 scope 不新增链接
- `configs` 的 `WORK_SPACE` 与计划一致；IDE 目录不链接 `configs`
- 冲突项备份可找到；原工程 `.docsconfig` 不变（无则仍不创建）
- 受管同步资源不含[安装过滤](parameters.md#安装过滤)条目；运行时校验脚本仍可用；第三方只链不改内容
- 结果摘要含实际 scope、IDE、target、失败项；按 [轻流程受众 A/B](../../../modules/core/writing/contracts/audience.md#轻流程-ab含-okf) 交付

## 维护

从元库根用 Bash 5+ 跑 `bash agent/dev/testing/run.sh --suite agent-install`；检查仓根 `bootstrap.sh` 调用兼容性。技能决策用同目录 `evals/evals.json`（见 [../tests/ACCEPTANCE.md](../tests/ACCEPTANCE.md)）。安装副本不含这些研发资源。
