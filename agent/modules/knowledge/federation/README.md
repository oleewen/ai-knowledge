# Federation 联邦模块（1 包，目标态）

> **定位**：存量库身份、层级、归属与消费关系、跨库解析、槽位与跨库变更/恢复；作为单个独立发布包。现有契约见 [contracts/federation.md](contracts/federation.md)。
> **边界**：默认离线，依赖 Instance 公开接口核实目标身份与权威文件（不读取 Instance 私有实现）；不反向依赖 Skill/`dev/`；不解析或改写知识正文业务事实。

## 文件级目标目录树

```text
agent/modules/knowledge/federation/
├── README.md            # 包边界、依赖矩阵、交接与验收
├── manifest.yaml        # 身份/版本/公开导出（目标态）
├── model/               # 逻辑对象：库身份、层级、链接与恢复记录
├── profiles/            # AI Knowledge Profile：层级/归属/消费/引用/槽位规则
├── manifest/            # knowledge-links.yaml 编解码与 Schema 版本
├── topology/            # 只读拓扑快照（基线/覆盖/未解析）
├── resolution/          # 引用解析、目标定位与链接生成策略
├── references/          # 跨库引用与渲染（分支/Tag/Commit 规则）
├── slots/               # 槽位派生、符号链接核对与修复计划
├── operations/          # 预览/执行共用不可变计划、按序加锁、基线复核、恢复
├── validation/          # 只读联邦校验器（汇总，不调用写入操作）
├── cli/                 # 包内统一 CLI（薄适配）
├── contracts/           # 现有契约（已落地）
└── tests/               # 多仓一致性、离线解析、并发冲突、部分失败/接续/回滚
```

## 身份、清单与拓扑

- 初始化时创建版本化 `knowledge-links.yaml`，JSON Schema 约束 `self`、`ownership`、`dependencies`、`sources`。
- `self.id`（`KB-<UUID>`）与 `self.layer` 是本库身份与层级真源；克隆/迁移/换父保留 ID，独立复制显式生成新 ID；目标登记分离 ID、定位与展示快照，实际身份不符时阻断。
- 只读拓扑快照记录基线、覆盖范围与未解析项；归属为双边登记的无环森林，消费为单边登记；允许合法环路并防重复遍历；按「消费库 ID + 实体完整身份」联合判重，允许多库消费同一实体；权威来源冲突须报告；消费登记不改变归属、不建槽位、不参与上行蒸馏。
- 向 Distill 提供上行蒸馏归属来源与覆盖缺口；向 Authoring 公开跨库引用影响分析；向 Indexing 公开 `self.layer` 与已授权跨库扫描范围（区分不可读目标与已排除目标）。

## 引用解析与链接策略

- 默认离线；解析目标身份与权威文件需通过 Instance 公开契约核实，不直接读其私有实现。
- 分离目标定位、引用策略与链接生成；按平台规则渲染分支、Tag 或 Commit 链接。
- 槽位按归属派生；首期使用可读名称符号链接并核对永久 ID；异常仅在显式授权后按计划修复。

## 公共执行机制与失败恢复

- 预览与执行共用不可变计划；按参与库文档根规范路径顺序加锁，锁内复核基线。
- 跨仓写入前在本机运行目录保存计划、必要快照与执行进度。
- 部分失败优先安全接续，也允许显式回滚；保护后续编辑（拒绝覆盖用户并发修改）；恢复/复验通过后清理恢复材料。
- 跨版本恢复前，先核对恢复记录格式是否在当前工具声明的可读范围内。兼容时按原计划重新加锁，核对已完成项的写后快照与未完成项的写前基线，再接续或按显式请求回滚。版本不受支持或基线冲突时停止写入，保留原记录与快照，报告所需兼容版本或冲突路径。
- 强制中断保留现场，由操作者核对后显式恢复；恢复失败阻断冲突写入。

## 版本、依赖与独立升级验收

- 包、清单、Profile、恢复记录格式、CLI 协议分别管理版本；规则就近维护；联邦校验器只读汇总，禁止反向调用写入操作。
- 依赖：`knowledge/instance` 公开身份/定位/无损写入接口（必选）；按需 Foundation Filesystem（摘要、备份、原子替换、文件锁）与 Git；不得依赖 Ontology Engine/Storage/Query、Skill 或 `dev/`。
- 验收：多仓一致性、离线解析、预览零写入、并发冲突、部分失败、接续、回滚与跨版本恢复；`knowledge-links.yaml` Schema 校验；消费单边不建槽/不参与蒸馏。
- 可点击链接只指向当前存在文件（如 `contracts/federation.md`）；未落地目录用文本标注。

## 公开输入输出

- 输入：`knowledge-links.yaml`（self/ownership/dependencies/sources）、参与库文档根、基线/快照、跨库共享范围、恢复记录与授权计划。
- 输出：只读拓扑快照（基线/覆盖/未解析）、解析目标/来源与链接策略结果、槽位/符号链接计划与修复结果、不可变跨库写入计划与逐项进度、恢复/回滚记录、验证报告；失败保留现场并按恢复记录接续或显式回滚。

## 联邦命令

联邦模块维护者负责 [write](federation-write.py)、[link](docs-link.sh) 与 [rewrite_http](rewrite_http.py)。按 [manifest](manifest.yaml) 物化，在源码与安装树分别用 Python 3、Bash 5 和 Python 3 调用。建联需要同树的 Foundation docs-core 和 lib。成功返回 0，失败返回非零。

旧 federation-write.py 与 federation-link 目录继续为既有脚本和测试单向转发，暂留至 2.0 评审。回退时恢复同版本包和转发器。覆盖已有文件时，recovery.rollback 的 expected 须传入审批时的目标指纹，缺失或不符即拒绝。用 federation-write 和 kb-link 套件验证。

## 切换前预览身份迁移

在源码仓库根执行以下命令，将示例路径换成实际的四个独立仓库根，每个根通过自己的 `.docsconfig` 定位知识目录和层级。只查列出的库，未提供的库不在结论范围内。

```bash
PYTHONPATH=agent python3 -B -m modules.knowledge.federation.identity_migration /workspace/enterprise /workspace/business /workspace/system /workspace/application
```

[预览命令](identity_migration.py) 读取 Markdown 的 `ontology.model_version`、`id` 和 `type`。v2 按正式契约校验。旧身份用 v1，换义类型缺版本时阻塞。旧 BS 的 Business Scenario 建议迁入 SCN，Business Segment 保留 BS 并核实责任，Business Service 暂不指定目标。系统 BR 需核实执行条件，正文明确写有「定义：业务政策」时建议拆出业务 BR。阶段编号保持原样。

例如旧 BSP-C 的正文写「定义：独立流程」时建议 BP-C。若写「定义：局部控制」，在「关系」下声明 `- parent: BP-ORDER` 且宿主唯一可查，则建议定位到 `BP-ORDER#BSP-C`。TPL、TS 同理引用 PD，仍需核实责任。ROLE、UR 按职责迁入 RR。MDG 建议迁入系统 DD，跨层 DD、BSD 保持身份并确认系统、企业各自的唯一主定义。

JSON 的 `mappings` 给出来源路径、版本、原身份、建议目标、层级、依据和引用方。反查统计「关系」「跨视角」下的实体关系声明和结构化引用字段，`affected_references` 提供引用文件与关系，`unchanged` 列出稳定身份。命令不写文件。退出码 1 表示 `blockers` 中有待核实项或冲突，相关建议不得切换。退出码 2 表示参数或库解析失败。退出码 0 只说明本次范围没有发现阻塞。

预览 43 类旧库时，只传授权可读根目录。用可重复的 `--uncovered west` 标出未覆盖库，缺层也列入 `uncovered`。首次运行从 `rollback` 获取原文件路径和 SHA-256，与原版本归档核对。复跑加 `--review review.json`，文件以原身份为键，每项提供 `sha256`、核实依据 `evidence` 及下表字段。旧样本缺模型版本时另给 `source_version`（来源提交的 8 至 40 位小写十六进制标识）。

| 来源 | 逐项核实字段 |
| --- | --- |
| 业务 PD | `line` 为 PL 身份，`products` 如 `{"SYS-WEB":"PD-SHOP"}`。无对应系统时保留阻塞 |
| 技术服务型 PD | `line` 和原供给目录。显式 Technical Service 可用 `services` 列出局部服务名 |
| 长期 FR | `requirement` 如 `FT-CANCEL#refund` |
| 应用 AC | `host` 如 `APP-ORDER/MS-SALE`，`capability` 为 AC，`operation` 为 AS 局部身份 |
| 旧 SYS 服务别名、API | 同一格式的 `host`，服务填 `operation`，入口填 `primary` 如 `AS-CANCEL` |
| 系统 DE、VO、DMS | `aggregate` 为 AGG 身份 |

`target_path` 相对目标库文档根，内嵌项落在宿主文件。`impact` 按可见入边递归列出受影响身份。`history` 保留评估快照和原文件摘要，不参与映射。清单只供预览，不注册别名或写入正式库。
