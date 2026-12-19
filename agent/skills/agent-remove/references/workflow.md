# agent-remove 工作流

1. `python3 -B scripts/remove.py preview --source SRC --store STORE --packages NAMES`
2. 核对将删除的根包与仍保留的共享依赖。
3. 授权后 `apply --approve DIGEST`。
4. 复验根包已移除，共享依赖仍在。
