# agent-upgrade 工作流

1. 判定来源：本仓或第三方。混合请求拆成两份计划。
2. 本仓：`python3 -B scripts/upgrade.py preview --source-kind repo --source SRC --store STORE --packages NAMES`
3. 第三方：只读盘点；CLI 须先核实。预览：`--source-kind third-party --packages NAMES`
4. 对照 gates 取得当前来源的实跑授权后 apply。第三方 apply 须带已核实的 `--cli`，由 `delegate_external` 执行。
5. 一个来源失败即停该来源写入，保留另一来源已成功结果，分别报告。
