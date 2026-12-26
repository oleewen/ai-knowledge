---
name: kn-build
description: >
  从已核验计划或已归档事实构建实体。触发：/kn-build。分流：文档地图 → kn-index；图谱 → kn-ontology。约束：不推进扫描基线。
---

# kn-build

构建、更新、核对或撤回实体，不推进扫描基线。

## 边界

| 负责 | 不负责 |
| --- | --- |
| 构建、定向更新、引用核对、撤回与删除 | 重建文档地图（→ kn-index）；重建图谱（→ kn-ontology） |

## 最短路径

1. [gates.md](references/gates.md) — 授权与停写
2. [workflow.md](references/workflow.md) — 预览、执行与校核
3. 异常 → [gotchas.md](references/gotchas.md)；误用分流 → [anti-patterns.md](references/anti-patterns.md)

## 最少输入 / 风险约束

撤回和删除分别核权。不推进扫描基线。

## 产出

实体正文与授权范围内的实体导航块。 脚本：`scripts/build.py`。

## 评测 / 脚本

包内测试 `tests/test_skill_package.py`。路由样本 [routing.json](evals/routing.json)。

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
