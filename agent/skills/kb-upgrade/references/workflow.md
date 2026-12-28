# kb-upgrade 工作流

1. `python3 -B scripts/upgrade.py list --source META`
2. 旧库先核实 `SOURCE`、`BASELINE_VERSION` 和完整 `BASELINE_COMMIT`。旧同名或同形版本不得按日期推断。新版本按日期和流水选取，可指定完整提交。执行 `preview --library LIB --source META --version VER --commit SHA --mode full|incremental`
3. 每库一批。授权后 `apply --approve DIGEST`，确认受管结构已对齐发布点，正文和联邦身份未改。全量覆盖受管结构；增量只迁移基线以来变化的文件。
4. 核对返回的独立备份。完成本批结构、正文和联邦关系验收后 `accept --approve ACCEPT_DIGEST` 才更新基线。
