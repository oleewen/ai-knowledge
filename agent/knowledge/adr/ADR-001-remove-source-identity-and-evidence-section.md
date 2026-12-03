# ADR-001: 废除来源身份与「依据与证据」段

## 状态

- 已接受（2026-12-03；已落地）

## 上下文

实体 Profile 原强制四段正文，其中第 4 段 `## 依据与证据` 与「来源身份」令牌用于机检可达溯源（`facts.source_identity`）。并行地，`docs-distill` / `docs-archive` 已在会话预览与确认书中完成来源核对，且契约写明 overview 非原始事实依据、`knowledge-evidence.py` 恒 `SKIP`。

双轨并存导致：正文必填段与过程核对重复；旧 EVID 落盘路径与 `governance_disabled` 冲突；校验与示例仍绑定已弱化的证据叙事。

用户确认删除「来源身份」与「依据与证据」，落地深度为：契约 + 校验 + 模板 + 四层 EXAMPLE + 拆除 evidence 工具/套件。

## 决策

1. **实体正文改为三段**：`关系` → `跨视角` → `详细说明`。不再要求、也不再校验 `## 依据与证据`。
2. **废除来源身份模式**：引用规范与校验不再认 `- 来源身份：…` 为合法必检项；该令牌不再作为 Profile 契约。
3. **过程依据归蒸馏/归档**：来源位置与版本核对继续只在 distill 预览、archive 确认书（及同类写前材料）中完成；不落独立证据文件，不写 DOC_DIR 操作/证据 YAML。
4. **重写 `knowledge-evidence.md`**：改为说明「无正文证据段；过程核对落点；历史 EVID 模板作废」。
5. **校验**：删除或旁路 `facts.source_identity`；无第 4 段不 FAIL；`facts.review` 对无过程声明的实体保持人工/NOT_RUN 语义，不因缺段结构失败。
6. **拆除**：`knowledge-evidence.py` 写入路径、`evidence_write` 计划落盘、聚合套件 `knowledge-evidence` 中依赖旧生命周期的用例——删除或改为显式废弃断言（优先删除不可达路径与失败套件债）。
7. **同步**：`okf-spec`、`knowledge-reference-rules`、`knowledge-validation`、entity/archive/build 模板与检查清单、四层 `*-EXAMPLE` 实体、bootstrap/okf 测试夹具。

## 后果

### 正面

- Profile 与真实工作流一致（过程核对 ≠ 正文第四段）。
- 去掉空心机检与坏掉的 evidence 写入路径。
- 示例与模板更短，结构校验更稳。

### 负面

- 定稿实体失去机检「源仍可达」指针；事后复验变弱（接受为明确取舍）。
- 未走 distill/archive 的手改/build 内容无统一正文溯源通道。
- 旧文档若仍含第 4 段：校验应容忍遗留段或一次性剥离 EXAMPLE；生产库迁移不在本 ADR 强制范围内（本元库 EXAMPLE 必清）。

### 后续行动

1. 批准本 ADR 后按实施计划改契约 → 校验/测试 → 模板/EXAMPLE → 拆工具与套件。
2. 跑受影响套件：`knowledge-validation`、`okf`、`docs-okf`、`docs-build`；确认 `knowledge-evidence` 套件移除或改注册表。
3. 不自动 commit；合并前人工确认。
