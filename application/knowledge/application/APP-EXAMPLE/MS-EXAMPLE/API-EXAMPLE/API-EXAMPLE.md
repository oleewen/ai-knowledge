---
ontology:
  version: 1
  model_version: v2
  id: "APP-EXAMPLE/MS-EXAMPLE/API-EXAMPLE"
  type: "API Endpoint"
  title: "示例 API：创建"
  description: "接口端点。"
  tags: ["application", "API"]
  timestamp: "2026-06-21T08:00:00+08:00"
  hierarchy: "API"
---
<!-- markdownlint-disable-next-line MD025 -->
# 示例 API：创建

## 关系

- implements_to: APP-EXAMPLE/MS-EXAMPLE
- implements_to: [APP-EXAMPLE/MS-EXAMPLE/AS-EXAMPLE](../AS-EXAMPLE.md)

## 跨视角

- maps_to: UC-EXAMPLE

## 详细说明

直接入口示例位于 CreateController.post（M1）。POST /v1/records 使用令牌认证并要求创建权限，未认证返回 401，无权限返回 403。通过授权后只调用上述主要 AS。

请求携带业务标识。缺失返回 400，成功返回记录标识，写入失败返回 500。超时可用原标识重试。v1 保留既有字段语义和错误码，新增字段须可选。以上为示例契约，未核实部署。
