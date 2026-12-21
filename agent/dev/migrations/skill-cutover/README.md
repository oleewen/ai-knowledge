# 技能入口切换演练

迁移维护者在[登记表](../registry.yaml)中保持 disabled。只演练匿名样本，从 26 个旧入口切到 34 个目标入口。每次命令新建临时目录，退出时清理。预览只读取构造好的样本。

在仓库根执行预览，核对 remove、retain、add 和 before。确认后将输出的 approval 值填入第二条命令。

```bash
python3 agent/dev/migrations/skill-cutover/migrate.py preview
python3 agent/dev/migrations/skill-cutover/migrate.py rehearse --approved '<审批摘要>'
```

旧命令允许指定外部根和事务路径，现已关闭。rehearse 一次完成执行、核验与恢复。保存标准输出的 JSON 可复核 preview、execute、verify 和 restore。核验通过且恢复摘要等于 preview.before 时退出 0，审批不符或演练失败时退出非零。

显式运行专项回归（包含故障注入和续跑）用 `python3 agent/dev/migrations/skill-cutover/rehearsal.py`。
