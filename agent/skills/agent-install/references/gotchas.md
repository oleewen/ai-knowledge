# agent-install 排障

症状 → 处置。流程/分流误用见 [anti-patterns.md](anti-patterns.md)；授权停点见 [gates.md](gates.md)。

| 症状 | 检查与处置 |
| --- | --- |
| Bash 版本错误或测试显示 SKIP | 用 Bash 5+；SKIP ≠ 通过 |
| 安装副本找不到元库 | `--meta` 指向含 `agent/` 的源码仓；见 [调用布局](parameters.md#安装副本调用) |
| 无法推断 workspace | 提供 `--workspace`；勿把 target 当 workspace |
| 推断工作区与全局值冲突 | 展示旧值与候选；用户选择后显式传 `--workspace` |
| 预览出现第三方技能链接 | 所选分类会暴露共享树已有资源；内容不覆盖，链接变化须在计划中 |
| 未给 agents 却出现多个 IDE | 默认 `cursor,codex,claude`；全量用 `a`/`all`；亦查 `AGENTS_OPT`，见 [参数表](parameters.md) |
| 目标缺少 README | 仅直接位于 `references/` 下的 `README.md` 例外保留；其他 README 排除 |
| 安装后找不到测试或评测 | 研发资源不安装；回元库维护，见 [安装过滤](parameters.md#安装过滤) |
| 重跑覆盖了本地定制 | 同名资源在同步范围；冲突备份只护 IDE 项，见 [覆盖边界](gates.md#覆盖边界须纳入预览与授权) |
| Windows `ln -s` 报 Operation not permitted | 安装器改用 junction（目录）/硬链接（文件）；在 Git Bash / MSYS / Cygwin 下用 Bash 5+ |
| 装好的技能 IDE 里看不到 | 若链接是 `.lnk` 模拟（受限沙箱无 cmd.exe 时回退），原生 IDE/WorkBuddy 不认；用 PowerShell `mklink /J`（目录）或 `/H`（文件）转 junction/硬链；普通终端下安装器已优先 junction |
| Windows 下没有 rsync | 自动回退 `cp -R` + 排除清理；见 [平台适配](parameters.md#平台适配) |
| IDE 列表记不全 | 支持 cursor、codex、claude、trae、kiro、workbuddy；`--agents=a` = 全部 |
| 测试套件在沙箱卡住 | 部分沙箱把 `rm` 做成交互确认；在普通终端用 Bash 5+ 跑 `bash agent/dev/testing/run.sh --suite agent-install` |
| 测试报 `rg: command not found` | 安装 ripgrep，或换可用 grep 的环境后重跑 |
