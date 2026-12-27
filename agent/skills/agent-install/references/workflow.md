# agent-install 工作流

主线步骤与脚本调用的 SSOT。授权停点见 [gates.md](gates.md)；参数真源见 [parameters.md](parameters.md)。

## 主线

1. **补参**：沿用用户已给参数；缺口按 parameters 补齐。用 Bash 5+。`--scope=m` 必须指定模块包名。技能路径源用 `--packages` 或 `--from`（只收路径），包名用 `--packages`；含 skill 的 `cli:` 依赖。默认不装 `agent-publish`/`kb-publish`，需要时显式点名（见[显式安装发布技能](parameters.md#显式安装发布技能)）。平台链接规则见 [平台适配](parameters.md#平台适配)。
2. **预览**：带 `--dry-run` 跑安装器，按下方「预览摘要」核对。仅预览请求到此结束。
3. **授权**：对照 [gates.md](gates.md) 核实实跑 `C` 覆盖同一计划；`WORK_SPACE` 推断冲突须用户选择后再显式传 `--workspace`。
4. **实跑**：真实环境经人工授权后手动去掉 `--dry-run`。仅当旧项有变更时，追加 `--approve-migration <摘要>`，填入获批预览的摘要。新装和无迁移重装无需追加。失败即停，见 [失败边界](gates.md#失败边界)。
5. **校核**：按下方「产物校核」验收；区分「预览完成」与「已安装」。通过受众 A/B 后交付。

双轨装机：先完成本技能实体树与 `WORK_SPACE`，再 `kb-install`。仓根 `bootstrap.sh` 选 both 时先调本脚本。已有元库可用 `--meta PATH`。仅配置 IDE 且已给 workspace 时，无须初始化知识库。

## 脚本调用

包级安装（只新增或复现，已装包会拒绝）：

```bash
python3 -B agent/skills/agent-install/scripts/install.py preview \
  --source "$CATALOG" --store "$STORE" --packages a
```

`install.py --packages`、`AGENT_INSTALL_PACKAGES`、`--packages-file` 与 `--lock` 只接受包名，不接受路径。默认安装跳过两个发布技能；显式安装示例：

```bash
bash agent/skills/agent-install/scripts/agent-install.sh \
  --meta "$REPO" --scope=s --agents=codex --workspace "$HOME/workspaces" \
  --packages agent-publish --dry-run

bash agent/skills/agent-install/scripts/agent-install.sh \
  --scope=s --agents=codex --workspace "$HOME/workspaces" \
  --packages "$REPO/agent/skills/kb-publish" --dry-run
```

用 Bash 5+ 预览单个模块及其依赖或默认安装。

```bash
bash agent/skills/agent-install/scripts/agent-install.sh \
  --scope=m --packages core/engineering/contracts --agents=codex --workspace "$HOME/workspaces" --dry-run

bash agent/skills/agent-install/scripts/agent-install.sh \
  --scope=a --target "$HOME" --agents=codex \
  --workspace "$HOME/workspaces" --dry-run
```

## 预览摘要

| 项 | 应展示 |
| --- | --- |
| 来源与选择 | 元库绝对路径、scope、IDE 列表；显式 `--packages` 时逐包列出精确版本、来源、目标路径、清单摘要和运行制品摘要；默认已跳过 `agent-publish`/`kb-publish`，显式点名时确认依赖闭包（含 `platform/distribution/publishing`）一并规划 |
| 实体树 | `$HOME/.agents` 下选中资源、覆盖方式、归属依据及[安装过滤](parameters.md#安装过滤)清理范围 |
| 链接 | 所选 IDE 及历史已接入 IDE 的必要模块链接，列明自有目录、第三方与非受管链接保护范围 |
| 全局迁移 | 摘要、旧实体和转发入口、全局指令逐处差异、备份及无法映射的引用。局部选择也要按[覆盖边界](gates.md#覆盖边界须纳入预览与授权)核对 |
| 工作区 | 最终 `WORK_SPACE`、显式或推断来源；冲突时列旧值/候选并待选择 |
| 状态 | 仅预览 / 等待实跑授权 / 当前授权已覆盖计划 |

dry-run 不改文件树；输出计划 ≠ 已安装。首次与更新都须说明本次 scope 的链接范围。包计划被固定后，执行直接消费该计划；预览后清单或制品变化、锁失配均须在目标写入前失败。显式更新才重新求解并预览。

## 失败事务

安装归属记录或平台发现入口写入失败时，整批恢复包文件、锁、归属记录、发现入口和 IDE 链接。非正常退出不自动冒充成功；按保留的 `.agent-install`/事务备份核对后恢复。

## 产物校核

实跑后检查：

- 按包安装时，核对 manifest.lock、ownership.json、environment.json 和 platform-discovery.json 的包集合。归属和环境目标相对共享安装目录，IDE 目标只用于接入。环境清单保留既有根包并加入本次显式选择。旧安装中未选且缺少环境记录的包按锁校验后保守保留为根包。
- 默认全量安装时，三份受管原件（session-path.md 与两个旧 ontology schema）齐全、内容匹配且引用均可解除，才会规划归档。预览中的 archive 绑定历史提交、文件数、路径和 SHA-256。需要本地 Git 提交 58567f8b。批准后先校验 ~/.agents/.agent-install/archives 下的 ZIP，再清理原件。解压到独立目录，按 manifest.json 核对 agent/ 下的文件。归档覆盖旧目录与 sdx-design/references 内的相对文档依赖，不包含仓库外部资料。
- 选中资源在实体树；IDE 链接指向对应实体（POSIX 符号链接 / Windows junction·硬链接）；历史已接入但未选的 IDE 不新增无关技能，未接入且未选的 IDE 不变
- 默认安装没有新增 `agent-publish`/`kb-publish` 实体、IDE 链接或锁条目；旧环境已装的这两个技能及其链接、归属记录保持原样；显式点名时技能、完整依赖闭包、精确锁、归属记录和 IDE 链接齐备
- `configs` 的 `WORK_SPACE` 与计划一致；IDE 目录不链接 `configs`
- 全局指令备份可定位，未映射引用及目标保留，无新增断链，重装不重复迁移或备份；原工程 `.docsconfig` 不变（无则仍不创建）
- 受管同步资源不含[安装过滤](parameters.md#安装过滤)条目；运行时校验脚本仍可用；第三方内容不变
- 结果摘要含实际 scope、IDE、target、失败项；按 [轻流程受众 A/B](../../../modules/core/writing/contracts/audience.md#轻流程-ab) 交付

## 维护

从元库根用 Bash 5+ 跑 `bash agent/dev/testing/run.sh --suite agent-install`；检查仓根 `bootstrap.sh` 调用兼容性。技能决策用同目录 `evals/evals.json`（见 `../tests/ACCEPTANCE.md`）。安装副本不含这些研发资源。
