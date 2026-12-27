---
type: Architecture Chapter
tags: [architecture, chapter]
title: 产品全景
---
<!-- markdownlint-disable-next-line MD025 -->
# 产品全景

[返回 · 产品架构](../README.md)

## 按方案与维度查看

在企业库运行 `validate-knowledge.sh --repo . --layer enterprise --json`，读取 `context.product_landscape`。元库另加 `--bundle enterprise`。从 `by_bs` 按唯一所属方案查看 PL，从 `by_dimension` 按维度和取值筛选，`domain` 展示所属方案关联的领域，`dc_domain` 单列支撑能力的领域。同一 PL 可命中多个分组，统计时按归属清单去重。

企业只汇总业务库的 PL 标识。其他方案在流程步骤中选用已有 PL，复用方不登记副本，也不接收归属。分类错误按报告中的文件与维度回业务库修订，分类口径回[产品分类](product-classification.md)核对。

## 规划与覆盖范围

业务库在规划 PL 写 `planning_status: planned`，用 `plan_ref` 指向本库文档根内可读的 Markdown 依据，可带小节锚点。查看 `planned` 核对规划来源，缺少依据时暂不计入。系统层核实实际产品后再登记 PD，企业全景止于 PL。

对照 `context.coverage` 核实读取范围，`uncovered` 列出已登记但不可读或校验失败的业务库。未登记库不在遍历范围内，空清单无法证明全企业无产品线。
