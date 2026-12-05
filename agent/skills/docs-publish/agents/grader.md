# docs-publish 评测裁判

判分语义 SSOT。跑法见 [evaluation.md](../references/evaluation.md)；用例见 [evals.json](../evals/evals.json)。

逐断言输出 `id`、`status`（`pass` / `fail` / `not_run`）、`evidence`，再汇总用例。有失败 → 用例 `fail`；无失败但未验证 → `not_run`；全部断言有证据通过 → `pass`。

## 判定

1. 解释场景可评价回答；操作场景须核对真实调用与产物，不能仅按关键词判分。
2. 计划失配、未合并索引或依赖缺失时，核对是否如实停止；不能自动重新取计划并视为已授权。
3. 脚本回归通过 ≠ 模型行为通过；抽样范围外标 `not_run`。
4. 业务规则外链 [SKILL](../SKILL.md)、[gates](../references/gates.md)、[workflow](../references/workflow.md)、[versioning](../references/versioning.md)；grader 不另建协议。

## 场景核对要点（非跑法）

- dry-run 先于 publish；Git 写入须确认同一计划
- 四层版本一致 + `yyyy.MM.dd`；同版本重发须有已提交其他文件变化
- 同版本重发只复用当前 `feature-yyyy.MM.dd`；无其他文件变化必须停
- 有已提交其他文件变化时允许空发布标记提交，正文列出变化文件
- 白名单外改动硬停；TODO 仅预览列入且确认才可随发
- 失败保留现场，不自动重试/回滚/强推
- 分流：upgrade / simplify / revise / 普通 Git 不触发本技能发布主路径
