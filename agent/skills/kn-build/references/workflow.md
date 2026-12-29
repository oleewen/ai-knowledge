# kn-build 工作流

1. preview 构建计划
2. apply 写实体
3. 需要时更新实体块，基线不动

## 应用身份维护

用户主动要求初始化、读取工程范围或预览联邦身份时，从本技能目录运行以下命令。默认只读，先展示范围与冲突。仅本次明确授权登记后才重跑 init 并传入预览返回的 token。

```bash
python3 scripts/maintain.py init --root "$ROOT" --plan plan.json
python3 scripts/maintain.py init --root "$ROOT" --plan plan.json --apply "$TOKEN"
python3 scripts/maintain.py inspect --root "$ROOT" --app APP-ORDER
python3 scripts/maintain.py federate --root "$ROOT" --app APP-ORDER --docs docs --review review.json
```

plan.json 最小示例

```json
{
  "app": "APP-ORDER", "boundary": "买家订单", "deployment": "单进程",
  "services": [{"id": "APP-ORDER/MS-ORDER", "duty": "订单取消", "evidence": "src/order.py"}],
  "sources": [{"repo": ".", "branch": "main", "scope": "src"}]
}
```

第一项定位主仓。关联仓追加如 `{"repo":"../pay","branch":"main","scope":"lib"}`。repo 相对主仓，scope 相对各仓，须存在于指定本地分支。范围不得重叠。业务服务可补单个 `bc`，如 `BC-ORDER`，纯技术服务可填 `technical_exemption` 依据。缺项保留待核对。

只创建主仓 `.application-knowledge/APP-ORDER.json`，不覆盖已有登记。该路径是工具私有上下文，可能被 Git 忽略，接入前须核实已纳入版本管理。下游读取 inspect 输出的 `context` 与 `sources[].root/scope/branch/commit`。commit 只表示观察到的分支尖端。核心路径按 evidence 进入 kn-extract、kn-archive 和本技能原有实体构建流程，分别授权。

review.json 由系统责任方提供。示例中的 enterprise 指向企业前提核验记录，systems 列出相对主仓的系统仓根，applications 列出可见主定义。须独立核实记录和导出范围。示例双方缺 BC，保留候选。

```json
{
  "enterprise": "评审记录 E1", "systems": ["../system"],
  "applications": [{
    "app": "APP-ORDER", "boundary": "买家订单", "deployment": "单进程",
    "services": [{"id": "APP-ORDER/MS-ORDER", "duty": "订单取消"}]
  }]
}
```

--docs 指向主仓内应用文档根，默认主仓根。读取已有 knowledge-links.yaml 需要 PyYAML。检查 mappings、blockers、rollback、blind_spots。引用按可见文本匹配，人工复核同名命中。reuse 仅为复用建议。冲突停在预览，禁止改写父库或旧身份。退出码 0 表示成功，1 表示预览有阻塞，2 表示输入或环境错误。

## 主干时效与分支预览

仅应用户请求运行 `python3 scripts/maintain.py freshness --root "$ROOT" --app APP-ORDER --review review.json`。只读本地提交，不签发授权，不推进基线。复核文件由调用方提供，放在登记目录外。示例中的 commit 换成实际已核实提交。

```json
{
  "app": "APP-ORDER",
  "records": [{
    "repo": ".", "branch": "main", "scope": "src",
    "commit": "0123456789abcdef0123456789abcdef01234567",
    "entity": "APP-ORDER/MS-ORDER/AS-CANCEL", "symbol": "order.cancel",
    "verified_at": "2026-12-01T00:00:00Z", "progress": "complete",
    "evidence": "src/order.py", "invalidation_scope": ["src/order.py"]
  }],
  "candidate": "dev",
  "external": [{
    "kind": "runtime", "version": "v2", "environment": "prod",
    "scope": "灰度买家 1%", "evidence": "trace#42"
  }]
}
```

- 每条记录按 inspect 登记的 repo、branch、scope 匹配。失效范围为仓根相对文件或目录。progress 可取 complete 或 partial。核实时间带时区。输入由维护人背书，查询只判断所列范围的版本时效，不验证符号语义或证据真实性。
- 票 12 可用 `build.freshness.compare(root, app, review_path)`（从 build 导入 freshness，路径用绝对 Path）。checks 中 record 保留原基线，target 是观察提交，changed 为登记范围差异，affected 为失效范围交集。忽略 .md、.rst、.adoc 和登记目录。缺失或不可达基线时 changed 为 null，按 rebuild 清单重核。records 为空可查看全部 unreviewed 范围。
- candidate 可选，仅比较主仓指定本地分支与记录基线，候选结果禁止归档为主干结论。票 13 可重跑比较 review_snapshot、sources 与 checks，另行核对目标快照并取得授权。
- external 可选，允许 upstream、config、test、deployment、runtime。即使源码无变化也逐项列入 external_reviews 待人工核对，禁止跨版本、环境和样本外推。退出 0 只表示查询完成，输入或来源不可读返回 2。

## 隔离候选章节

仅在候选模型支持完整校验时使用。以下命令从逻辑库 `$LIB` 的正式分支读取已提交的五视角 `knowledge/<视角>/chapters/**/*.md`。历史重建把 `--branch main` 换成 `--commit "$SHA"`，使用完整提交。派生目录须独立，历史版本可能缺少当前实体，建议使用另一空目录。

```sh
python -B scripts/build.py chapters validate --root "$LIB" --branch main --output "$OUT"
python -B scripts/build.py chapters build --root "$LIB" --branch main --output "$OUT"
```

每份主定义用二级标题和正文。类型、ID、宿主各占一行。简单文本写 `- 属性 owner: 组织`，每个关系目标单写一行，如 `- 关系 parent: BD-A`。嵌套属性和列表使用局部 YAML（PyYAML），键为 `attributes`、`relations` 或 `bindings`。

````markdown
## 订单流

- 类型: VS
- ID: VS-ORDER

订单确认后进入履约阶段。

```yaml knowledge
attributes:
  stages:
    - local_id: VSS-CONFIRM
      requires: [EC-CONFIRM]
```
````

- 引用须能核实。可重复传入 `--upstream "$OTHER@$SHA"`，上游章节参与完整校验，只生成本库实体。
- 测试配置示例为 `bindings: [{path: settings.json, field: cache.ttl, scope: 测试, unit: 秒, max: 300}]`。路径相对逻辑库，按同一提交提取 JSON 字段。跨仓在条目中另写 `repo`、`commit`，并传 `--source 名称=本地仓根`。只读取绑定的完整提交，失联标待核实。配置不能证明生产运行达标。
- `validate`、`index`、`query --id 完整身份`、`export` 只读。JSON 返回 `commit`、`library`、`upstream`、`model`、`model_sha256`（候选 Schema 摘要）、`validation`、`entities` 和 `changed`。升级复核要求成功退出、版本与来源相符、`validation=full`、`changed=[]`，另查证据范围。导出遇到过期产物或失效引用会失败。
- 仅 `build` 写入模型路径、`templates.json` 和带产物摘要的 `index.json`。遗漏、碰撞或人工改写时停写。未完成事务需先核查恢复。此入口不推进正式扫描基线。
