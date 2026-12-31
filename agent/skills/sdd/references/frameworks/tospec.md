# ToSpec 适配

核对[工作区](../contracts/workspace.md)。grilling 收敛共识，to-spec 对应 spec.md，设计放 design.md，to-tickets 对应 issues/。受限调用 to-spec、to-tickets、implement-spec 与 implement，分别限定草案、发布、编排与实施的写权。tdd 默认完整调用，code-review 按风险复用方法或独立审查。影响分析调用 change-impact-analysis，交付由 sdd 主持。缺件且无等效入口则暂停相关步骤。

## 追问入口

仅在点名或确需追问时解析 `@grilling`，也接受宿主的 `$` 前缀。sdd 与 grilling 独立安装和升级，不自动安装或直接引用仓库源码。按可调用性依次选择，软链指向同一入口时只算一次。

1. 优先使用已安装的仓内新版。核对安装来源、清单和实际入口，确认能加载其追问工作流与门禁。
2. 新版不可用时，回退到来源已核实的 mattpocock/skills 原生 grilling。向它传入相同节奏和交接要求。上游默认批量追问，收窄为单题时按受限调用记录。
3. 均不可用或宿主无法区分来源时，只暂停追问及依赖它的工作，说明缺项。未点名追问且材料充分时可直接继续。

两版默认一次一问，等用户回答后再选下一问。用户明确指定其他节奏时遵从。禁止借切换入口绕过权限限制。

## 实施入口

按[风险分级](../capabilities/review.md)逐批核验 implement、行为变更所需的 tdd 和高风险审查所需的 code-review。多票需要原生编排时核验 implement-spec，只交给它有效票图和规划范围。入口缺失或无法隔离时暂停相关步骤，交用户决定是否由 sdd 接管。主 Agent 保留认领、派工、集成和写票权。原生步骤不得提前清理工作树。
