# agent-upgrade 参数

| 参数 | 含义 |
| --- | --- |
| `--source-kind repo\|third-party` | 必选来源 |
| `--source` / `--store` | 本仓升级的目录与环境 |
| `--packages` | 本次升级对象 |
| `--approve` | 预览计划摘要 |
| `--cli` | 已核实的第三方 CLI 可执行文件；apply 必填 |

第三方命令由已核实的生态 CLI 提供，不猜参数。预览不调用 CLI。
