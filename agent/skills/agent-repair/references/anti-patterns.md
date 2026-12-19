# agent-repair 反模式

| 误用 | 正确落点 |
| --- | --- |
| 借修复安装新版本 | agent-upgrade |
| 用修复做首次安装 | agent-install |
| 覆盖用户手改文件 | 停写并保留现场 |
