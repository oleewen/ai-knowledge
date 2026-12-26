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
