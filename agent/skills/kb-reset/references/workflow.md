# kb-reset 工作流

1. `python3 -B scripts/reset.py preview --target T --level generated|structure|full`
2. 核对影响范围和保留的身份、联邦关系。
3. 完整重置准备备份，授权后 `apply --approve DIGEST --backup DIR --overwrite`。
4. 完整重置复验备份可恢复、身份与联邦仍在，并按来源层级模板重建后复验。
