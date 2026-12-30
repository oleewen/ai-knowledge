---
name: kb-init
description: >
  /kb-init 为有远端的 Git 仓库创建知识库、接管已有目录或补缺入口。
  默认只读预览；旧结构转迁移，不覆盖业务正文。
---

# kb-init

## 边界

| 负责 | 不负责 |
| --- | --- |
| 创建、接管、补齐库入口 | 迁移、改名、换层、改写正文、提交或推送 |

## 最短路径

先核对[授权门禁](references/gates.md)，按[执行步骤](references/workflow.md)预览、确认并复核。异常见[停写处理](references/gotchas.md)。

## 最少输入 / 风险约束

明确库目录、名称和层级。依[门禁](references/gates.md)按风险确认，禁止用旧摘要批准新范围。

## 产出

仅补建 `knowledge.yaml` 和 `README.md`。命令入口为 [init.py](scripts/init.py)。
