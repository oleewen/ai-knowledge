---
id: openspec
name: OpenSpec
---

# OpenSpec 适配

按 change 名、schema 和本地 openspec-* 指令核对依赖。默认受限调用 explore、propose，保留 proposal 的动机和增删改场景，把 delta specs 映射到 spec.md，设计取舍到 design.md，tasks 到 issues/。apply 后以 verify 结果和候选版本留证，归档与同步另核授权。

入口强制改写 changes/ 或主规格时，按许可复用差量分析方法。缺 schema 或不能隔离同步且必须调用时暂停相关步骤。

## 业务票与验证

以 change、schema、文件路径和提交号或摘要记录来源版本。保留 delta 中删除和改名的原场景。直接复用可独立验收的纵向任务。若 tasks 按层划分，把退款接口和存储按申请行为合票，共用的状态校验同时关联审核票。

在票中保留业务行为与来源的多对多引用，不生成票内 Task。将候选提交、verify 覆盖的场景和结果记入 evidence/。原件只读，不双写或同步覆盖。来源变化时按引用做增量影响判断，仅复核受影响的票和证据。约束无法保留时暂停相关步骤。通用工具只读统一产物，实施以已确认的票及有效修订为准。
