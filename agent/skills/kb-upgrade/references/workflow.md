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

## 不兼容迁移的隔离预览

只在迁移副本上执行。固定旧库、同版原模板、配置、引用清单和基线。先逐项清点旧实体与章节，在副本补齐主定义、唯一宿主和上级域。核对业务身份、跨库引用与例外。不能确认的事项先交业务负责人裁决。旧版 BS 可直接读取标准 v2 实体，其他实体先整理为章节声明。旧 EC 的责任域填入 domain，旧 UC 的直连填入 behaviors。先补齐 UC 的 uses 和 AC 的 behaviors。涉及绑定来源、复杂嵌套改名或非标准实体时，先在隔离副本核实并补章，不能凭文件名推断。

```bash
python -B agent/skills/kb-upgrade/scripts/upgrade.py migrate \
  --library OLD_COPY --source OLD_TEMPLATE --version v2 --review REVIEW.json
```

报告放在两目录之外。首次可用空对象。处理原生 BS 时填入已核实的唯一企业父库 `enterprise_parent`。版本限定 v2 到 definitions-1。按主定义和宿主判型，保留稳定 ID。确需更名时用 `moves` 给出唯一旧局部 ID 到新局部 ID 的映射，逐一检查宿主与关系。业务曾用名仅留在检索正文。工具只在本次调用读取映射。

1. 对照 `allocations` 逐条核实主责组织、承接组、对象、限制与例外。使用记录保留原意，不能据此指定消费。核对 `samples`，逐项区分改动、依赖和来源。清理候选须另行核对全部业务引用并逐项取得删除授权，本命令不清理。
2. AI 逐段对照原文与 `draft`，核对拆分、合并、遗漏和新增。叙事修正用 `rewrite`，按相对文件名给出唯一原行到新行的映射，仅修正本行当前语境的旧称。历史、引文和代码原样保留。改完重新预览。其他语义冲突回到补章步骤处理。
3. 业务负责人和引用验收人复核后，在同一报告填写本次 `digest`、实际 `reviewer`、`verdict`（通过为 `pass`）、逐文件独立核准的完整正文 `checked`，以及 `decisions`。每个文件分别填写 `forward`（旧事实去向）和 `reverse`（新事实依据）。禁止机械回填草稿作为证据。工具不认证报告身份或判断语义。
4. 原命令复跑。只交付无差异的 `candidate`，其中含章节、关系图和从空集合重建的预览索引。仅将章节交给隔离库，按四层固定提交再执行正式构建、查询和索引比对。预览索引不能替代发布产物。未通过则放弃候选，复核原文、引用、配置及基线摘要，外改保留现场。联邦切换另行验收，不将迁移报告交给单库 apply。
