# kb-upgrade 工作流

1. `python3 -B scripts/upgrade.py list --source META`
2. 同日多个提交时选定完整提交，再 `preview --library LIB --source META --version VER --commit SHA --mode full|incremental`
3. 授权后 `apply --approve DIGEST`，确认受管结构已对齐发布点，正文和联邦身份未改。全量覆盖受管结构；增量只迁移基线以来变化的文件。
4. 验收后 `accept --approve ACCEPT_DIGEST` 才更新基线。
