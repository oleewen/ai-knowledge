# docs-link 反模式

误用 → 正确落点。症状见 [gotchas.md](gotchas.md)。

| 误用 | 正确落点 |
| --- | --- |
| 内容更新 / 同步远端当建联 | 各仓普通 Git 工作流；槽位可达 ≠ 内容已同步 |
| 用 link/child 登记共享 SYS 消费 | `--dependency-add/remove`；见 [federation-config 消费定位](../../../modules/knowledge/federation/contracts/federation.md#消费定位) |
| 全量 `--check` 后批量 repair | check 只读；repair 须单 `--target` — [gates](gates.md) |
| URL 首次建联或脚本内 clone/pull | 首次 link 用本地目标 Git 根；不发起网络 |
| 普通建联授权含正文 HTTP 改写 | `--rewrite-http` / unlink `--downgrade-http` 须单独确认 |
| cwd 非法仍代 `cd` 或猜源根 | 停；要求切换工作区 — [workflow](workflow.md) |
| 知识库未装却靠建联补齐 | [docs-install](../../docs-install/SKILL.md) |
