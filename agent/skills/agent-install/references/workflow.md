# 安装流程

1. 确认来源与目标主目录。按[参数表](parameters.md)选择包，缺件或断链选原组合。
2. 运行 `bash scripts/agent-install.sh preview --home "$ISOLATED_HOME"`，单模块追加 `--packages core/writing`。使用已安装副本预览源码时还需核实元库与研发门禁可用。
3. 按[授权规则](gates.md)核对下列信息，批准后按原计划执行。真实主目录按[源码激活参数](parameters.md)单独预览和批准。
4. 核验 `.agents/manifest.lock`、`.agents/.agent-install/environment.json`、受管文件、链接和 CLI。脱离源码复验技能入口。

## 预览摘要

列出来源、目标、所选根、依赖、版本差异、逐技能 CLI、降级、保护项、冲突与 `approval`。源码另报回归证据。外部路径优先检查根技能，否则只查直接子技能，逐项审阅指令、脚本、权限和网络去向，不执行来源代码。
