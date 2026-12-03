# ADR-001 Implementation Plan

> 执行授权：用户已批准 ADR-001 并选「批准并开始落地」。不自动 commit。

## 文件地图

| 单元 | 路径 |
| --- | --- |
| 契约 | `okf-spec.md`、`knowledge-evidence.md`、`knowledge-reference-rules.md`、`knowledge-validation.md`、`knowledge-profile-v2.md` |
| 校验 | `okf_lib.REQUIRED_SECTIONS`、`knowledge_validation/core.py`（去 source_identity）、相关 upgrade 分支 |
| 模板/技能 | entity-template、archive/build 引用 |
| 示例 | 四层 `*-EXAMPLE.md` 去第 4 段 |
| 拆除 | `knowledge-evidence` 套件注销；evidence 写入入口废弃说明 |

## 任务

- [x] T1 契约三段化 + evidence 重写
- [x] T2 okf_lib + core 校验
- [x] T3 模板与技能文案
- [x] T4 EXAMPLE 批量去段
- [x] T5 拆套件/工具债（`knowledge-evidence` 已从聚合注册表移除）
- [x] T6 跑 knowledge-validation / okf / docs-okf / docs-build（均通过；另测 test-core / docs-link）
