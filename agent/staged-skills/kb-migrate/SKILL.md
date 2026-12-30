---
name: kb-migrate
description: >
  预览、授权执行或回退历史知识库结构迁移：把旧 .docsconfig 与
  knowledge-links.yaml 无损转换为当前 knowledge.yaml，保留正文、非 KB 配置与身份。
  默认只读，未知结构停止，不提交或推送。
---

# kb-migrate

## 边界

| 负责 | 不负责 |
| --- | --- |
| 识别旧结构，迁移到当前 `knowledge.yaml` 目标，验证正文、身份、关系和引用 | 新建知识库、维护新关系、改写正文或实体、创建关系软链 |
| 备份、锁内复验与失败选择性回退，保留并被外改文件 | Commit、Push、切换分支、升级 Agent 安装或追版本 |

## 最短路径

依[迁移门禁](references/gates.md)确认范围，按[执行步骤](references/workflow.md)预览、授权执行与核验；异常与回退见[停写处理](references/gotchas.md)。

## 最少输入 / 风险约束

明确目标知识库目录（或旧配置所在仓库）。依[迁移门禁](references/gates.md)确认；先预览再凭 approval 执行。未知格式/版本、身份冲突或外改立即停止。只改本批结构文件，不默认提交、推送或迁移真实用户库；失败或中断只恢复本批未被后续修改的文件并留证。

## 产出

迁移预览、经批准后的结构切换结果或回退报告。命令入口为 [migrate.py](scripts/migrate.py)。
