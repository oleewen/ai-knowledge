---
name: kb-link
description: >
  查看、校验或授权维护知识库之间的 parent、children、references 关系。
  默认只读预览，按双方授权写入，不建立软链或同步状态。
---

# kb-link

## 边界

| 负责 | 不负责 |
| --- | --- |
| 查看与校验库关系；预览、建立、变更、解除归属和普通引用 | 初始化知识库、迁移旧结构、改写正文、Commit 或 Push |
| 按双方授权写入，显式才允许单边声明 | 自动克隆缺失库、逐实体建联或维护同步状态 |

## 最短路径

先核对[授权门禁](references/gates.md)，按[执行步骤](references/workflow.md)查看、预览并确认。异常见[停写处理](references/gotchas.md)。

## 最少输入 / 风险约束

明确两侧库路径与动作。依[授权门禁](references/gates.md)确认；默认编排双边，未获另一方写入许可时须显式选择单边，不静默降级。引用只写消费库。

## 产出

只读关系报告，或经批准后的关系元数据写入结果。命令入口为 [link.py](scripts/link.py)。
