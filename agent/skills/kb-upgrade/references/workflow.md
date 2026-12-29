# kb-upgrade 工作流

1. `python3 -B scripts/upgrade.py list --source META`
2. 旧库先核实 `SOURCE`、`BASELINE_VERSION` 和完整 `BASELINE_COMMIT`。旧同名或同形版本不得按日期推断。新版本按日期和流水选取，可指定完整提交。执行 `preview --library LIB --source META --version VER --commit SHA --mode full|incremental`
3. 可加 `--model-commit SHA` 单独选定模型。核实 MODEL_VERSION 和模型来源。全量比较受管模板，增量比较上游变化项。两者均保留本地定制、旧样例和上游删除项。
4. 按下表处理 `route`。参数与证据变化后重新预览，保留完全相同的输入并用新摘要执行 `apply --approve DIGEST`。核实独立备份、内容、身份及联邦关系后，执行 `accept --library LIB --approve ACCEPT_DIGEST`。外改或来源失效时停止。

| route | 动作 |
| --- | --- |
| noop | 无变化，结束 |
| diagnostic / upgrade-agent | 核实版本证据或升级工具，禁止写入 |
| federation | 不兼容，交迁移及联邦切换，禁止单库写入 |
| templates | 仅核对导航和模板，不重建实体 |
| compatible | 核对本库影响，按下文完成构建复验 |

## 单库影响

若来源模型提交有 `agent/modules/knowledge/distribution/renames.json`，按旧模型版本、目标模型版本逐级取映射，键值采用 `类型.旧字段` 和 `类型.新增字段`。核对 corrections 中的行号、原文及建议，获批后在主定义中修正声明与有效引用并提交，重新预览。保留历史引文。禁止全局替换。

预览和应用时，用 `--upstream DIR@SHA` 指定上游库目录和完整提交，用 `--build-source NAME=DIR` 指定章节绑定的来源仓根目录。两项均可重复，来源名须唯一。来源提交由章节绑定，`--source META` 仍指模板发布库。验收沿用已批准的参数。

检查 build_plan。commands 为空时无需重建。否则执行列出的 kn-build chapters build 和 validate，两次使用同一独立输出目录和固定提交。重跑预览时传 `--output DIR`。工具用完整模型重新解析并比对 index.json、templates.json 和全部实体，缺失、多余、过期或外改均停写。禁止手填验证结论。build_error 未解决不得推进基线。

## 语义复核

conflicts 交人工裁决。即使 Git 合并无冲突，出现 review_required 时也须由 AI 逐项核对 merged、mentions、原模板、定制、目标模板、关联规则及引用。矛盾或依据不足时停止。以 `--review FILE` 传入实际 JSON 报告，包含 digest（取本次 review_required.digest）、reviewer、verdict、reason 和 rules（本库模板相对路径到规则原文的映射）。仅 pass 且原文和摘要可核对时允许继续。报告身份及判断由验收人核实。
