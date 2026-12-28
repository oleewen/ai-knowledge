# agent-publish 工作流

## 运行清单

1. 通过 `AGENT_OFFICIAL_GIT` 指定已检出的官方 Git 仓库。源码和发行仓须有干净的提交。使用同一官方源时保持 origin URL 一致，无 origin 的隔离仓按本地路径识别。
2. 在仓外准备请求 JSON。下例选择一个技能根，约束契约版本。验收文件相对源码仓根，须已提交，使用 unittest 在临时 HOME 中验证所选组合。用例须实际使用每个根包，逐个移开任一根包时应失败，完整组合须全部通过。若有 CLI，另传 `cli` 名称到精确版本的映射，制品取自源码提交的 `agent/cli/<名称>/<版本>`。
3. 用 `scripts/publish.py preview --meta <源码仓> --record <请求> --output "$AGENT_OFFICIAL_GIT/releases"` 查看精确锁、制品摘要、验收范围、回归缺口和 Tag 计划。`plan` 同样只读。
4. 明确批准后改用 `apply`，附加 `--approve <approval>`。同版内容漂移、原包验收范围不符、输入改变或验证失败均停止。根约束、平台和验收文件路径须匹配。仅改同一路径下的测试时，按新摘要重新验收，沿用原锁，不写记录或创建 Tag。

```json
{"version":"2026.1228.1","roots":{"skill:demo":"[1.0.0, 2.0.0)"},"acceptance":"agent/dev/test_bundle.py"}
```

## 记录与复现

包以清单固定的发行号存入 `releases/<版本>/<包名>`。组合目录保存 `index.json`、`manifest.lock`、`checksums.sha256`、`compatibility.yaml` 和 `plan.json`。本地记录不自动提交。经授权提交至官方仓后，安装端从其 HEAD 读取，禁止改写旧记录。

在相同的正式源配置下，用安装入口 `preview --home <隔离目录> --lock <manifest.lock>` 或 `--version <组合版本>`。批准后再用 `apply --approve <approval>`。升级入口使用 `preview --source-kind repo --store <隔离目录> --source <锁中来源> --packages <根包>`。

升级保留已装根约束。升级后的 `.agents/manifest.lock` 可单独传给 `--lock`，无需指定发行号。入口从正式索引核对原根范围、精确包和 CLI 绑定，重建升级快照并逐字节比对锁，不重新求解。

## 边界

仅在隔离适配器中演练 `--tag` 和 `--push`，分别用 `--approve-tag` 与 `--approve-push` 核对预览中的独立摘要。命令行未配置适配器时拒绝操作。局部失败时保存输出中的 `receipt`，先核对已完成项和停止位置。不自动重试，不调用知识库发布或第三方更新。
