# kb-publish 工作流

1. `python3 -B scripts/publish.py list --source META`
2. 同日多个提交时 `select --version VER --commit SHA`；不能唯一确定则先确认。
3. `preview --root META --version VER` 后授权 `apply --approve DIGEST`。
4. 复验四层版本、本地提交标记 `docs-publish: version yyyy.MM.dd` 和新的完整提交。不推送远端。
