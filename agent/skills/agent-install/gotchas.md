# agent-install 陷阱

| 现象 | 处理 |
| --- | --- |
| Bash 版本错误或测试显示 SKIP | 使用 Bash 5+ 可执行文件；SKIP 不算通过 |
| 安装副本找不到元库 | 用 `--meta` 指向含 `agent/` 的源码仓库；见 [调用布局](references/parameters.md#安装副本调用) |
| 无法推断 workspace | 提供 `--workspace`；不要把 target 当 workspace，或为此创建 `.docsconfig` |
| 推断工作区与全局值冲突 | 展示旧值和候选值；用户选择后显式传 `--workspace`，不能自行补参绕过 |
| 预览出现第三方技能链接 | 所选分类会暴露共享树内已有资源；内容不覆盖，链接变化须纳入计划 |
| 未给 agents 却出现多个 IDE | 默认即 `cursor,codex,claude`；要全量须显式 `a`/`all`；亦查 `AGENTS_OPT`，见 [参数表](references/parameters.md) |
| 目标缺少 README | 仅直接位于 `references/` 下的 `README.md` 例外保留；其他 README 排除，研发目录内的参考索引也不安装 |
| 安装后找不到测试或评测资源 | 研发资源不安装；回到元库执行维护命令，范围见[安装过滤](references/parameters.md#安装过滤) |
| 重跑覆盖了本地定制 | 同名资源属于同步范围；冲突备份仅保护 IDE 项，见 [覆盖边界](references/gates.md#覆盖边界) |
| Windows `ln -s` 报 Operation not permitted | 已自动改用 junction（目录）/硬链接（文件）；无需管理员权限。确认在 Git Bash / MSYS / Cygwin 下运行 Bash 5+ |
| 装好的技能 IDE 里看不到 | 若链接是 `.lnk` 模拟链接（受限沙箱无 cmd.exe 时的回退），原生 Windows 程序（IDE/WorkBuddy）无法识别——它只是快捷方式文件。须用 PowerShell `mklink /J` 转换为 junction（目录）/`mklink /H`（文件），原生程序才可见；普通终端下安装器已优先用 junction |
| Windows 下没有 rsync | 安装器自动回退 `cp -R` + 排除项清理，功能一致但增量效率低；详见 [平台适配](references/parameters.md#平台适配) |
| IDE 列表记不全 | 支持 cursor、codex、claude、trae、kiro、workbuddy，`--agents=a` 表示全部 |
| 测试套件在沙箱里卡住 | 某些 Agent 沙箱把 `rm` 包装为交互确认版，导致 `rm -rf` 清理临时目录挂起；在普通终端用 Bash 5+ 运行 `tests/run.sh` 即可 |
| 测试报 `rg: command not found` | 部分断言依赖 ripgrep；安装 rg 或改用 grep 环境后重跑 |
