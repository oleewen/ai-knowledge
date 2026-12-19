# kb-link 工作流

1. `python3 -B scripts/link.py view --doc DOC` 或 `check --doc DOC`
2. 检查只报告，不修复。
3. 写入先 `--preview`，再用对应 `--authorize` 与 `--approve`：link / reparent / unlink / consume-add / consume-remove / repair / rewrite / resume / rollback。
4. 写前复核基线指纹，写后复验清单与槽位。
