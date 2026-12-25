# 库存分配能力与扩展点

v2 业务库只维护一份 DC-STOCK。关系段用 `maps_to: BD-ORDER` 指定唯一领域，也可指向任一适用的企业 BSD。用 `parent: EC-STOCK` 表明主分解链，子 DC 的 parent 可指向同域或祖先域的 DC。另用 `supports_to: EC-SALE` 表达额外支撑。企业库不回写下层关系。

## 标准方与声明方

在 DC-STOCK 的 ontology 内以字符串列表存放 EP。点位由宿主与局部 id 定位，调整顺序不改变引用。BI-ORDER 由企业声明 warehouse 维度，允许 explicit 取值。

```yaml
extension_points: ['{"id":"allocate","identity_contract":"BI-ORDER","inputs":["order"],"outputs":["stock"],"immutable_constraints":["reserve"],"variable":["strategy"],"required":false,"allow_default":true,"default_behavior":"nearby","selection_mode":"exclusive"}']
```

海外业务库在 BR-BONDED 的 ontology 内声明保税仓策略。每一条绑定引用行为自身，也可由 ACT 或 BP 声明。输入输出须与标准相同，changes 只能列出 variable 中的项。不得改写不变约束。

```yaml
extension_bindings: '[{"extension_host":"DC-STOCK","extension_point":"allocate","identity_condition":{"warehouse":"bonded"},"behavior_ref":"BR-BONDED","inputs":["order"],"outputs":["stock"],"changes":["strategy"],"order":2}]'
```

## 公开查询

目录参数为各逻辑库的 docs 路径。标准方沿相邻治理父链读取 BI。校验扩展时，读取范围需包含标准宿主与行为声明。跨库查询显式传入所有参与方，结果只覆盖传入范围。

```python
from modules.knowledge.federation.capability_extensions import declarations, resolve, trace

chain = trace(stock_docs, "DC-STOCK")
owners = declarations(stock_docs, "DC-STOCK", "allocate", providers=[overseas_docs])
result = resolve(stock_docs, "DC-STOCK", "allocate", providers=[overseas_docs],
                 values={"warehouse": "bonded"}, sources={"warehouse": "explicit"})
```

owners 以行为 ID 定位声明文件。示例选中 BR-BONDED。身份不足影响结果时返回 UNVERIFIED。无匹配且必需时返回 GAP，非必需且允许回退才选默认。exclusive 多项命中时返回 CONFLICT 并停止选择。composition 返回全部命中项，ordered 按整数 order 升序返回执行计划。
