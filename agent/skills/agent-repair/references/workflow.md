# agent-repair 工作流

1. `python3 -B scripts/repair.py preview --source SRC --store STORE --packages NAMES`
2. 核对手改、缺失项和版本是否仍为原基线。
3. 授权后 `apply --approve DIGEST`。
4. 复验文件回到原版本，锁未升版。
