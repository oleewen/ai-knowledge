# 模型评测资产迁移台账

本台账记录退役模型评测前的资产去向。原始台账有 47 条用例。当前按 evals.json 登记 46 条，已退出清单的 ID 另保留原始记录，10 组端到端场景按场景 ID 登记。路由样本继续由确定性契约检查覆盖。

## 路由与技能用例

| Skill | 用例 ID | 去向 |
|---|---|---|
| agent-install | agent-install-trigger-001 | 人工验收清单：agent-install/tests/ACCEPTANCE.md |
| agent-install | agent-install-project-001 | 人工验收清单：agent-install/tests/ACCEPTANCE.md |
| agent-install | agent-install-workspace-001 | 人工验收清单：agent-install/tests/ACCEPTANCE.md |
| agent-install | agent-install-infer-001 | 人工验收清单：agent-install/tests/ACCEPTANCE.md |
| agent-install | agent-install-authorization-001 | 人工验收清单：agent-install/tests/ACCEPTANCE.md |
| agent-install | agent-install-confirmed-001 | 人工验收清单：agent-install/tests/ACCEPTANCE.md |
| agent-install | agent-install-failure-001 | 人工验收清单：agent-install/tests/ACCEPTANCE.md |
| agent-install | agent-install-not-trigger-001 | 人工验收清单：agent-install/tests/ACCEPTANCE.md |
| agent-install | agent-install-not-trigger-002 | 人工验收清单：agent-install/tests/ACCEPTANCE.md |
| agent-install | agent-install-both-fresh-001 | 人工验收清单：agent-install/tests/ACCEPTANCE.md |
| agent-install | agent-install-both-existing-001 | 人工验收清单：agent-install/tests/ACCEPTANCE.md |
| agent-install | agent-install-inferred-conflict-001 | 人工验收清单：agent-install/tests/ACCEPTANCE.md |
| agent-install | agent-install-shared-tree-001 | 人工验收清单：agent-install/tests/ACCEPTANCE.md |
| agent-publish | agent-publish-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| agent-remove | agent-remove-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| agent-upgrade | agent-upgrade-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| agent-upgrade | agent-upgrade-not-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| doc-merge | doc-merge-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| doc-review | doc-review-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| doc-revise | doc-revise-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| doc-simplify | doc-simplify-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| kb-install | kb-install-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| kb-link | kb-link-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| kb-publish | kb-publish-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| kb-reset | kb-reset-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| kb-upgrade | kb-upgrade-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| kn-agent | kn-agent-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| kn-archive | kn-archive-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| kn-build | kn-build-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| kn-distill | kn-distill-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| kn-extract | kn-extract-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| kn-index | kn-index-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| kn-ontology | kn-ontology-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| kn-review | kn-review-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| kn-tag | kn-tag-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| sdx-analysis | sdx-analysis-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| sdx-architecture | sdx-architecture-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| sdx-decision | sdx-decision-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| sdx-design | sdx-design-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| sdx-domain-division | sdx-domain-division-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| sdx-fsd | sdx-fsd-trigger-001 | 技能触发与输出检查，实际断言待复核 |
| sdx-prd | sdx-prd-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| sdx-review | sdx-review-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| sdx-solution | sdx-solution-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
| sdx-srs | sdx-srs-trigger-001 | 技能触发与输出检查，实际断言待复核 |
| sdx-test | sdx-test-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |
## 退役记录

以下为原始登记。缺件场景现由安装技能按原组合重装，事务失败由安装事务恢复。

> | agent-repair | agent-repair-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |

> | sdx-feature | sdx-feature-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |

> | sdx-function-spec | sdx-function-spec-trigger-001 | 原有 packages tests 的 Skill 触发与输出检查；后续差异以实际回归测试覆盖为准 |

## 隔离行为场景

| 场景 ID | 主要承接 |
|---|---|
| install-isolated-all | agent-install/tests/ACCEPTANCE.md 的预览、授权及无外部写入检查 |
| legacy-identity-read | 既有 knowledge-validation 迁移、旧 API 隔离回归测试 |
| federation-consumption | 既有联邦边验证与 knowledge-validation 测试 |
| operation-recovery | 既有 kb-link operation journal 恢复测试 |
| unlink-dependency-block | 既有 kb-link live consumer 阻断测试 |
| evidence-lifecycle | 既有 knowledge-evidence 创建、绑定与 check 测试 |
| evidence-change-recovery | 既有 knowledge-evidence refresh 与 previous 约束测试 |
| upgrade-snapshot-preserve | 既有 kb-upgrade 快照与正文保留测试 |
| upgrade-compat-gate | 既有 upgrade-compat 严格门禁测试 |
| reinstall-history-safe | 既有 kb-install operation journal 与重装保护测试 |

场景定义保留至迁移验收确认所有承接测试存在并通过。未找到可对应的既有测试时，须先补测试或说明退役理由，再清理模型执行资产。

## 尚待验证

本台账完成了逐项盘点与拟定去向，不代表对应自动化测试已证明与旧模型断言等价。删除行为用例或隔离场景前，必须核对指定回归测试的实际断言，或记录其退役理由。当前已新增的 agent-install 清单只承接其高风险授权与写入场景。其余行为用例及 9 组隔离场景仍需按实际断言复核，复核通过前保留原始资产。
