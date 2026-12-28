# kb-publish 工作流

1. `python3 -B scripts/publish.py list --source META`
2. 首次发布自动写入唯一的 `KB-Cutover: 1` 提交尾注。每日流水从 1 开始，同日递增。选定发布点用 `select --version VER --commit SHA`；不能唯一确定则先确认。
3. `preview --root META --version VER` 后授权 `apply --approve DIGEST`。
4. 复验四层版本、本地提交标记 `docs-publish: version yyyy.MMdd.N` 和新的完整提交。不推送远端。
