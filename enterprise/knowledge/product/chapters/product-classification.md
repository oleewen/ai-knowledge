---
type: Architecture Chapter
tags: [architecture, chapter]
title: 产品分类
---
<!-- markdownlint-disable-next-line MD025 -->
# 产品分类

[返回 · 产品架构](../README.md)

## 维度与适用条件

企业在本章页首元数据中逐维登记 `product_dimensions`。没有分类要求时省略该字段。以下仅演示格式，采用前要核实业务方案和取值。

```yaml
product_dimensions:
  market: [single, "*", retail, wholesale]
  channel: [multi, BS-EXAMPLE, web, shop]
```

每行依次写选择方式、适用范围和可选值。`*` 覆盖所有 PL，BS 标识只匹配唯一归属方。适用时 `single` 恰选一项，`multi` 至少选一项，选值不能重复。不适用时不填。

## 产品线引用

业务库在 PL 的 `ontology` 中写 `product_classes: ["market=retail", "channel=web", "channel=shop"]`。调整分类只改引用。归属取 PL 的 `parent`，领域取所属 BS 已核实的 BD 或 BSD 父关系，支撑能力的领域经 PL 的 `supports_to` 或 `capability_refs` 找到 DC，再取其唯一的 `maps_to` 责任域。禁止另填 `bs`、`domain` 或 `dc_domain`。在[产品全景](product-landscape.md)核对归类结果。
