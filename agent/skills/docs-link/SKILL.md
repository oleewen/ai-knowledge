---
name: docs-link
description: >
  登记或注销上下级知识库，更新双边 knowledge-links.yaml 与联邦槽位软链；检查或修复已登记 child 槽位。
  触发：/docs-link、建联、换父、注销、槽位检查/修复、消费登记增删。
  分流：内容更新 → 各仓普通 Git；应用设计只读中央 ASD → sdx-design；知识库安装 → docs-install。
  约束：轻流程 C/M/S/F；cwd 须为合法源 Git 根；真写先 dry-run；不 clone/pull、不提交；不写操作记录。
---

# docs-link

在源 Git 根处理相邻层归属（`company→solution`、`solution→system`、`system→application`）及单边消费登记。

## 边界

| 负责 | 不负责 |
| --- | --- |
| `--link`/`--unlink`/`--check`/`--repair`；双边清单与槽位 | 内容更新 / clone / pull / 提交（→ 各仓 Git） |
| `--dependency-add/remove` | 用 link/child 登记消费关系；猜路径、代 `cd`；按操作 ID 续办 |
| 唯一归属树；本机写入锁与指纹冲突保护 | 应用设计撰写（→ sdx-design）；批量 repair；DOC_DIR 操作 YAML |

## 最短路径

1. [gates.md](references/gates.md) — 预览授权、批次与 HTTP 改写
2. [workflow.md](references/workflow.md) — 解析、检查/修复、建联/注销、消费登记
3. 异常 → [gotchas.md](references/gotchas.md)；误用 → [anti-patterns.md](references/anti-patterns.md)
4. 验收 → [evaluation.md](references/evaluation.md)

## 最少输入 / 风险约束

源 cwd（合法 Git 根）、互斥动作、target（check 全量可省）。真写须同参 dry-run 预览 + 授权。`--rewrite-http` / `--downgrade-http` 须单独明示。`path` 只存 `${WORK_SPACE}/…`；旧格式/缺配置/越界即停。`--resume` / `--operation-check` 已停用，引擎拒绝。

## 产出

双边 `knowledge-links.yaml`、联邦槽位软链。不落 DOC_DIR 操作记录。脚本：

```bash
bash <技能目录>/scripts/docs-link.sh --link --target <目标仓库根> --app-name <名称> --dry-run
```

## 评测 / 脚本

运行时：`scripts/docs-link.sh` 及同目录模块（须 Bash 5+、Git、Python 3）。维护：聚合 `--suite docs-link`；联邦写入另跑 `federation-write`。判分 [grader.md](agents/grader.md)；用例 [evals.json](evals/evals.json)。
