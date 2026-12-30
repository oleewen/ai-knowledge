# 工单 20 四层交易联合验收

2026-12-30 UTC，`sdd/business-kb-redesign-20`，集成输入 `9293f280491f7aaa58c86851801e2ba78622e1a1`。Python 3.12.11。共识 §6–§8 SHA-256 `1326123d5b4b699207c627924f800c1456a7880591b7869463426ae35d605cd9`，父规格 `ac4347652be6d8079fbb0b17eb2ea6f6e82f1fc2bd345ab76e62a0542f780eed`。基线 base20 的 17 项不计入本次结果。

## 证据与结论

| 范围 | 结论 | 观察依据 |
| --- | --- | --- |
| I01 本地模型 | PASS，整体 INCOMPLETE | 四层 11 章加临时补充，100 个可见身份。统一校验退出 2，预览 PASS 1、FAIL 0、UNVERIFIED 1。BSD-EXAMPLE 缺授权，不能据此批准切换 |
| I01 反例 | FAIL（预期拒绝） | 把 EVT-CANCELLED.direct 指向 BO-ORDER，统一校验退出 1。该反例未进入正例 |
| I02 重建与恢复 | PASS（隔离范围） | 从空目录构建，逐层比较声明、关系、原文和证据。跨票覆盖移章、增量唯一结清、缺章保护、外改拒写、四库中断恢复。03 的 inventory.yaml 和 test_preflight.py 核对的是固定提交 2c0b9e56 的六个可见输入 |
| I03 四层反查 | PASS（设计） | 交易主责经 BS-EXAMPLE 反查创建和买家取消。复核写取消申请，结清与订单取消分离，退款子流程写退款申请。沿 BO-ORDER、AGG-ORDER、ENT-ORDER 双向查到 DS-ROW。取消另查 AB、AC、AS、API 和 UC。未将通用订单结构当作专用接口实现 |
| I03 签收与事件 | PASS（合成） | 物流 BE-SIGNED 由履约 BP 核实，A 回单迟到、B 重复，最后签收 10:05，模拟期限 10:07，模拟确认 10:09 UTC。订单系统对创建、确认、取消、完成各设一条 direct，状态变更对取消只作 partial。映射仅在临时章内，不能证明消息送达或处理 |
| I03 缺库和隔离 | PASS（边界） | 移走应用后 DS-ROW 返回空集、UNVERIFIED，导出被阻断。同仓无联邦登记的独立根可查 BD-CONTROL，查不到样例 EVT。19 另验隔离安装和 seed |
| B43 真实执行 | UNVERIFIED | 可独立核验的生产执行凭据为 0 份。四层都可见时查询和构建仍返回 runtime=UNVERIFIED。没有生产授权、真实政策与时限、持久化记录、复核日志、支付受理或到账流水、库存释放回执、物流签收原件、消息处理日志、部署与指标证据 |
| 分支适用性 | NOT_APPLICABLE | 共识 §6.2 和 AC-CANCEL 的 C03 对未支付取消豁免退款受理，仍需库存回执。另一个已支付但未取消的交付订单不适用取消退款，台账拒建。已支付取消的整笔受理和到账分别核实，缺凭据不能豁免 |

输入取自 `examples/ecommerce/` 四层章节、`candidates.yaml`、`creation_15.yaml` 和 `receipt_18.py`。测试独立指定模拟编排，未把 refs 转成执行顺序。保留 PD-ORDER 对 PL-ORDER 的原引用，未认定与 PL-EXAMPLE 等价。两个订单分别走取消退款与双包裹交付。退款两分项受理可满足模拟交接，未证明到账。

## 旧格式收起范围

仅对本次临时 Git 副本执行。先构建 definitions-1 的 BP-CREATE#ST-MAKE，核对 definitions-2 下 POS-CREATE 仍指向 ACT-CREATE。四层各执行 build、validate、index、query、export。按来源章、实体、模板和索引枚举活动文件，核对旧字段、旧键和旧路径。省略应用、增加未登记读取文件、残留旧锚点均会阻断。检查通过后把旧输入与派生目录整体移出活动树，保留历史，再跑全部 20 个入口组合并比较四层全部实体。跨票测试单独运行。

此处只覆盖该副本的消费者和旧步骤格式。未退役共享解析器。03 登记的生产消费者全集、未接入库、旧内嵌扩展和 BSD 映射、正式读写切换及全生产回退仍为 UNVERIFIED。未授权任何正式退役。

## 复验

在指定工作树根用 Bash 执行。独立审计 7 项通过（57.719 秒），跨票回归 253 项通过（404.644 秒），两组均退出 0。合计 260 项。

```bash
PY=/Users/only/workspaces/ai-knowledge/.venv/bin/python
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD" PYTHONPATH=agent:agent/dev/integration
"$PY" -B -m unittest agent.dev.integration.test_four_layer_audit_20 -v
"$PY" -B -m unittest -q agent/modules/knowledge/ontology/model/tests/test_*.py agent/dev/migrations/business-kb-redesign/test_preflight.py agent/modules/knowledge/authoring/production/archive/tests/test_archive_api.py agent/skills/kn-archive/tests/test_batch.py agent/dev/integration/test_build_{chapters,admission}.py agent/modules/knowledge/authoring/production/build/tests/test_build_api.py agent/dev/integration/test_ecommerce_{creation_15,cancel_16,refund_17}.py agent/dev/integration/test_{receipt_18,delivery_19}.py agent/modules/knowledge/distribution/tests/test_protection.py agent/skills/kb-upgrade/tests/test_federation.py
"$PY" -B - <<'PY'
import ast
from pathlib import Path
path = Path("agent/dev/integration/test_four_layer_audit_20.py")
tree = ast.parse(path.read_bytes(), filename=str(path))
imports = [n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
assert not any(".test_" in name for name in imports)
tests = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")]
assert len(tests) == len(set(tests)) == 7
print("AST OK", len(tests))
PY
git diff --check
git diff --cached --check
```
