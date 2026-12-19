# agent-publish 工作流

## 运行清单

1. 读取当前 `manifest.yaml` 清单集合与上次已发布版本、摘要。
2. 调用 `release_plan(previous, packages)`；输入根包、清单、可选锁和制品字节。只保留发生变化的包。
3. 对完整依赖组合执行预检和验收；未通过不记录发布。
4. 生成组合记录：精确锁、制品 SHA-256、验收范围与根包组合。
5. 按 `modules/<name>/v<version>` 或 `skills/<name>/v<version>` 创建包级 Tag，并把运行制品写入 `releases/<版本>/<包名>`。仅写入已授权路径。

## 记录与复现

`releases/<版本>/` 记录 `manifest.lock`、`checksums.sha256`、`compatibility.yaml`。验收范围必须包含实际运行的组合验收；验收记录只在精确版本和制品摘要匹配时继承。`agent-install --lock <manifest.lock>` 按锁复现；版本或摘要失配在写入前失败。

## 边界

不调用知识库发布，不调用 `agent-upgrade`。实际发布默认不执行，需用户明确授权。本地组合计划用 `scripts/publish.py`。
