# agent-upgrade 排障

| 症状 | 处置 |
| --- | --- |
| 未安装的包 | 分流 agent-install |
| 第三方 CLI 未核实 | 停在计划，不写盘 |
| 委托失败 | 报告 stopped，保留原锁 |
