# 意图澄清契约（Agent SSOT）

> **定位**：跨 skill 复用的**写前意图澄清**唯一真源。  
> **分工**：推进环 / 用户动作 / 重开 / 前文回改见 [modules/core/collaboration/contracts/unit-cycle.md](unit-cycle.md)；写后提问能力见 [modules/core/collaboration/contracts/grilling.md](grilling.md)。  
> **主线口令**：`澄清 → 生成 → 烤干`。

**最后更新**: 2026-10-23

**落地状态**：技能族名单与公共分工见 [skills/routing.md](../../../../skills/routing.md)。

---

## 与 grilling / 推进环的边界

本文只管写前目标、范围、缺口与路径。缺口提问可复用 [grilling fallback](grilling.md#fallback) 的格式，阶段仍是意图澄清，不称「写前 grilling」。动作与写入权限见 [单元推进协议](unit-cycle.md)；`G` 仅表示写后深挖。

---

## 公共六项清单

写前必须输出（技能可追加字段，不可删减公共项）：

1. **本段/单元目标** — 本轮要写清什么  
2. **范围 / 非范围** — 写什么、明确不写什么  
3. **已知缺口** — 未知/冲突；无则写「无」  
4. **禁止臆测项** — 不得编造的事实、数字、路径、ID、承诺  
5. **写后烤干预判** — 按下文「写后触发」给出默认或强制升级说明  
6. **写入路径/容器** — 仓库根相对路径或终稿锚点  

输出时须标明：**当前阶段：意图澄清**。

---

## 收口到「可以写」

1. **无缺口**（第 3 项为「无」，且无未决冲突）：一屏列出六项（含推荐填空）→ 用户 `C` 后写入。  
2. **有缺口/冲突**：按 [modules/core/collaboration/contracts/grilling.md](grilling.md) fallback **一次一问**填缺口 → 再一屏确认 → 写前 `C` 后写入。  
3. 未获写前 `C`，**不得**写入当前段/单元正文。

`C` 在写前与写后同符异义，阶段横幅与动作细则见 [modules/core/collaboration/contracts/unit-cycle.md](unit-cycle.md)。

---

## 写后「烤干」触发

默认表、强制升级与阶段标记统一见 [单元推进协议](unit-cycle.md#写后烤干触发)；六项中的预判按该规则填写。

---

## 边界

技能绑定要求统一见 [单元推进协议](unit-cycle.md#技能-binding-要求)。参数向导在首轮容器创建前执行；本文在每段/单元写入前执行，不替代参数向导或业务模板。
