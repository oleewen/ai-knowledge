# questioning · 提问策略（目标态）

[发布清单](manifest.yaml) · [包接口](contract.md)

> **定位**：逐问与分轮批量提问策略，供 `clarification` 与 `grilling` 复用；纯协议包，不依赖 Foundation 运行时。
> **边界**：本包只定义问题表达、分流与收敛节奏；领域提供检查条件与风险，Skill 绑定具体动作。

## 职责与边界

| 负责 | 不负责 |
| --- | --- |
| 逐问、分轮批量策略；问题优先级、合并与排队 | 意图澄清的完整流程（→ clarification） |
| 输出可回答的问题格式与选项；缺口阻塞判断 | 决策挑战与裁决（→ grilling） |
| 提问轮次、上限、何时停止追问 | 授权范围/失效（→ authorization） |

## 文件级目标目录树

```text
agent/modules/core/collaboration/interaction/questioning/
├── README.md        # 本包边界、目录树与验收
├── manifest.yaml    # 包身份/版本/公开导出（目标态）
├── contracts/       # 提问协议语义（Markdown）
├── strategies/      # 逐问、分轮批量、停止条件规则（YAML/JSON Schema）
├── src/             # 轻量选择/合并算法（无运行时依赖）
└── tests/           # 逐问/批量策略、边界与幂等
```

## 公开输入输出

- 输入：待澄清主题、已知上下文、领域检查条件、提问预算（轮次/批量大小）。
- 输出：按优先级排序的问题列表、批量/逐问模式、缺口与阻塞原因；不替调用方做业务判断。

## 依赖与独立升级验收

- 无运行依赖；`clarification`、`grilling` 依赖本包公开契约。
- 验收：包清单与版本独立、策略回归通过、问题不重复、预算耗尽时明确报告未决缺口；未运行策略不得算通过。
