# 业务知识库迁移预检与恢复计划

**03 · planned · 暂停正式切换。** 迁移负责人可在隔离副本复查下列差异。生产库清单、授权、生成文件策略和恢复责任尚未闭合。本登记没有执行入口，不授权写库、删除、发布或双写。

- 需求依据为 112 轮共识 §3、§4、§7，SHA-256 `1326123d5b4b699207c627924f800c1456a7880591b7869463426ae35d605cd9`。对应父规格 R01、R09、D08、O02、O03 和 B34–B43。
- [三版治理契约](../../../modules/knowledge/ontology/model/contracts/governance.md#隔离候选的分类与迁移)区分正式 v2（44 类）、设计基线 `d0bd1924` 的 definitions-1（43 类）和 definitions-2（45 类，只读预览）。切换前正式库继续由实体维护结构化事实，目标由已验收章节负责。按库、模型版本、完整身份、宿主、局部 ID 匹配，禁止按前缀替换。
- 盘点时间为 2026-12-30 UTC。固定的元仓提交是 `2c0b9e5694f2206f71589ec4d068e4eb8686d51e`。下文路径按[清单](inventory.yaml)中的库根定位，清单中的文件路径相对仓根。此次正式写集为空。

## O02 逐库差异

清单的 `libraries` 列出可见实体，`references` 给出每个文件内各标识出现的行号，含定义、序列化字段、正文、链接路径和导航。共 108 个文件、831 个“文件、标识、行号”组合。限定身份同时命中宿主和局部名，不能把命中次数当作关系数。下表和后续逐跳核对说明哪些引用影响迁移。

| 可见输入 | 当前实物 | 预演的变化与阻塞 |
| --- | --- | --- |
| enterprise | 20 个实体，34 个章节文件 | 逐项裁决 3 个 BSD，复核 BD、EC、BS 授权、BU、BI 与价值阶段。保留 VC、VS、TC 的主定义和局部标识 |
| business | 2 个实体，18 个章节文件 | 保留 `BP-EXAMPLE`、`PL-EXAMPLE` 及归属 `BS-EXAMPLE`。章内缺这两个稳定 ID，先补主定义。缺 DC、ACT、服务条目及扩展依据，不能仅从摘要重建 |
| system | 25 个实体，28 个章节文件 | 审查含旧 BSD 目录的 6 个文件、BC 映射、产品与系统归属、UC 两路承接。逻辑 DS 转 DB，复核 DD、ENT、APP |
| application | 17 个实体，4 个章节文件 | 3 个 TBL、1 个 PDS 按表与非表分别对照应用 DS，逐项核实新旧身份和子类型。沿 MS 查全部 AS、API，复核数据读写、MW 和 CMP 绑定 |
| fulfilment、technology-service 测试副本 | 分别为 BO、BP 两份和 PL 一份 | 仅提供跨方案查询对照。履约 BO 和交易案例的同名对象分开核实。平台 PL 服务不可移入交易库 |

四层模板合计 64 个实体文件，与共识 §6 的 64 个业务候选统计范围不同。另将仓根电商样例 `examples/ecommerce/` 的 11 个章节文件、31 个声明作为独立重建输入。该样例中 `BSD-EXAMPLE` 已属交易，`BC-ORDER` 引用它，`PL-ORDER` 与模板 `PL-EXAMPLE` 身份不同。系统 `DS-ORDER` 的类型已是 DB，应用 `DS-ROW` 引用该存储。不得合并两套快照、改写历史引文或把样例装进正式查询。

**遗漏库与阻塞范围。** 四层 `knowledge-links.yaml` 只有 meta，没有已挂载的 parent、child 或 dependency。生产企业、交易、订单系统及订单应用四库的仓址、提交和双边登记均未核实。履约、物流、技术服务及其下级库未接入，支付、库存的外部责任方与凭据不可见。其他消费方、未登记库、外部索引和运行实例的全集未知。对应授权、入边、接管和运行结果均为 `UNVERIFIED`。夹具可见不解除生产阻塞。

### BSD 拆并与责任

| v2 旧身份与父级 | 当前双向引用及主责线索 | 候选去向，均待授权 |
| --- | --- | --- |
| `BSD-EXAMPLE` ← `BD-EXAMPLE` | `EC-EXAMPLE` 映射，交易主责 | 核对订单自治边界与 `BS-EXAMPLE` 的根域授权 |
| `BSD-EXAMPLE-L2` ← `BSD-EXAMPLE` | `EC-DELIVERY` 映射，履约主责，物流和技术服务协同 | 核对 `BS-FULFILLMENT`，不可继承交易方案父域 |
| `BSD-EXAMPLE-L3` ← `BSD-EXAMPLE-L2` | `EC-SIGN` 映射，物流主责 | 核对 `BS-LOGISTICS`，与履约交接不证明同一子域 |

正式预览时每行分别登记全部旧键、全部新键、逐条入边去向、来源提交与原文锚点、责任人裁决及逆向对照。未裁定的新键留空并暂停。具体按下列规则预演。

1. 一对一时，企业持续治理的部分转 BD，自治部分迁往对应 BS 的 BSD。根只指向一个获授权 BD 或其后代，子只指向同 BS 的唯一父 BSD。验证无环。不能把原三级树整棵搬入交易。
2. 一对多时，按责任拆出企业治理部分和各 BS 自治部分，给每个新主定义分配唯一身份。逐条分流旧子节点、条款、EC、DC、BC 和消费方引用。一个引用确需多目标时核对允许的基数，禁止复制整组关系。
3. 多对一时，先证明同责同义、宿主与授权相容。逐源保留原文、差异及来源，裁决冲突后合并重复边。不同 BS 同名可并存。旧 L2、L3 没有合并依据。历史快照保持原样，退役身份不得复用。

复核 `parent/children`、`maps_to/mapped_by` 两端。目标 EC 只能归 BD，DC 可归 BSD 并独立声明支撑 EC。旧 EC 映射和 BS 的“使用”记录均不能推导 DC、授权或责任转移。`EC-PLATFORM` 原本直接映射 `BD-EXAMPLE`。复查 `VS-PURCHASE#confirm`、`#deliver`、`VS-CANCEL#cancel` 的能力要求及四个 BS 的分配。同步审阅企业域图、章节与目录、业务 README 和系统链接。业务模板无 DC 实体，走查临时构造的 `DC-VIEW → BSD-EXAMPLE-L2` 仅作反例。

### 旧 ST 和扩展

| 来源定位 | 拟迁往 | 必须跟随或暂停的引用 |
| --- | --- | --- |
| 履约夹具 `BP-REUSE#view` | BP 活动位置保留局部键 `view`，指向 `ACT-VIEW` | 已接单、仓配组、自动、已核对、候选与选用 `PL-EXAMPLE`、下一跳 `end`。静态夹具缺 ACT 主定义，暂停 |
| 同一 BP 的 `#end` | 终止编排位置，保留 `view → end` 和完成结果 | 不生成 ACT。保持调用返回、汇聚、分支、等待、异常、补偿等控制引用的原语义 |
| 交易 `BP-EXAMPLE` 步骤表第 29–32 行 | 申请取消、释放库存、核实退款逐项核对活动与责任方，汇总核对完成条件及缺证等待 | 四行都没有 ST 局部 ID。保留支付状态、预占号、请求号、凭据与去重条件。不得用行号造 ID 或替库存、支付方声明执行 |
| [v2 库存扩展样例](../../../modules/knowledge/federation/contracts/capability-extensions.md) | `DC-STOCK#allocate` 的输入、输出、保留约束、变化范围、互斥策略归唯一 DC 下的独立 EP | 先核实唯一预留位置。海外 `BR-BONDED` 的绑定拆为提供方 BS 下的 EI，只实现该 EP，保留规则引用、仓库条件和顺序。缺提供方身份、集成授权与目标位置，暂停 |
| [definitions-1 历史测试](../../../modules/knowledge/ontology/model/tests/test_business.py) | `BP-A#ST-A` 对照 `ACT-X`，`#ST-B` 无活动也无控制证据，暂停。另一个案例 `BP-A#EP-X` 按费用契约分离 | 保留 `BI-X`、channel、region、`BS-B` 来源及折扣和税费次序。缺 DC、实现及授权证据，不能把字符串或默认值自动转 EI |

四层模板未见结构化 `steps`、`extension_points`、`extension_bindings` 或 `extensions` 实例。后两行只演示旧格式。正式清点还须按[旧流程契约](../../../modules/knowledge/federation/contracts/process-activity.md)展开序列化字段，按宿主区分同名局部 ID，保持同一 ACT 的各次引用独立。复核 SCN、调用与返回、RR、BR、BO 转换、BI、产品与数字化要求、UC 上下文及正反向查询。角色移到 BP 活动位置或运作方式 EI。同步核对业务方案文档、产品视角 README、产品架构和产品概述的旧步骤说明。

逐条配对 v2 的点位和绑定，以及旧候选 BP、ACT、BR 的内嵌扩展。固定逻辑留在宿主。可扩展位置由引用方声明条件与失败接管，用反查验证 EP 只有一个目标。EI 按类型引用唯一 BP、ACT、BR 或绑定角色与服务方式。当前 BS 的集成、BI、适用条件和执行授权逐项核实。EP 无默认实现，旧默认行为不得沿用为自动回退。缺证、冲突、递归或执行失败时暂停，保留历史选用版本。

### 有效引用逐跳复核

以清单行号回到原文件核对字段、链接实址和条款。以下是可见样本中的依赖方向及反查路径，箭头表示走查顺序。下游单侧声明由同版反向索引验证，不能把反查结果手填到上游。

| 路径 | 当前核对结果与目标缺口 |
| --- | --- |
| 企业到产品 | 从 `BS-EXAMPLE` 反查 BP、PL 的 parent，再从 PL 反查 `PD-EXAMPLE`。BP 与 PL 正文互指。履约 `BP-REUSE` 通过候选与实际选用复用该 PL，依赖登记不能丢。交易消费 `PL-PLATFORM-EXAMPLE` 和 `TC-MESSAGE`，平台归 `BS-TECH`。核对 subscribe 条目、TC 子项和系统技术概述，选型未证明部署 |
| 产品到系统 | PD → PM → FT → UC，另查 PD 下 SR 的条款、UC 和 AC。目标核实 SYS 下 PD 对 PL 的 line、FT 对 PD 的归属与可选模块。两个 UC 均须分别复查 ACT 和本 PL 服务，旧 SC、AB、AC 关系不能代替。当前未见可验证的两路绑定 |
| 系统到应用 | PD → SYS → APP → MS，限定宿主为 `APP-EXAMPLE/MS-EXAMPLE`。创建链核对 `UC-EXAMPLE`、同名后缀的 SC、AB、AC、AS、API。取消链从 `UC-CANCEL` 查 `SC-CANCEL`、`AB-CANCEL`、`AC-CANCEL` 和 `AC-RELEASE`。反查 `AS-CANCEL`、`AS-REFUND` 承接前者，`AS-RELEASE` 承接后者。取消 API 指向取消 AS 和 UC，释放没有独立 API。核对 C01–C03、退款复核与到账凭据 |
| 域与聚合 | `BC-EXAMPLE` 未明确映射 BSD。旧 L2/L3 路径下有 BC、两个 AGG、三个 AB。核对 PM、APP、MS 到 BC，UC 到 AB，DE 到订单聚合，两个 DMS 到退款聚合，VO 到 BC。目录与同名 BO 不决定归属。签收按物流凭据 → 履约核实 → 交易展示查双包裹，通知回执不证明签收 |
| 数据及技术 | `DD-EXAMPLE ← DS-EXAMPLE ← ENT-EXAMPLE`，APP 引用旧 DS。核对逻辑 DB 的 SYS 宿主和 ENT 的聚合、数据域。主表、明细表和快照关联 ENT，`TBL-REPLAY` 有技术表豁免。逐项核定 APP 下 DS 的 carries 和 store_ref、AS 读写、MW 存储、CMP 到两个 MW 及 MW 到 TC。运行状态仍为 `UNVERIFIED` |

对每个变更键沿[联邦登记](../../../modules/knowledge/federation/contracts/federation.md)递归核对父子、槽位、双向依赖及其他消费方，按库和完整身份去重。补查局部锚点、别名与无 ID 叙述、跨库 HTTP、限定身份下属、阶段材料、治理记录、证据依赖、导航和导出。每条有效边记录原声明方、字段或锚点、旧新目标、迁移或解除依据和反查结果。仍生效的派生事实需迁移依据、独立复核或获准撤回。设计示例、占位符、目录片段及历史引文单列，不能据字面命中改写。此表覆盖可见案例，缺库、歧义和未复核的语义引用阻止相关迁移、退役和删除闭环。

## O03 生成文件待裁定

[候选 Schema](../../../modules/knowledge/ontology/model/schemas/definitions-2.json) 给出预览路径，现行树有按域、宿主嵌套的实体，隔离重建还有 `derived/index.json`。这些实物不足以决定正式路径或 Git 跟踪策略。**两项均为 UNVERIFIED。** 在取得有权责任方的版本化裁定前，不移动、删旧、修改忽略规则或自动纳入版本管理。

- 逐类裁定生成实体、索引、反向关系和导航块是否跟踪，未跟踪产物如何绑定来源、备份、重建和验收。保留人工区、OKF 元数据、关系、跨视角与详细说明。
- 逐库批准旧路径到新路径对照，核验宿主消歧、同名碰撞、大小写、相对链与 HTTP、安装清单和旧路径退出方式。先查移章，缺章保护旧产物。删除另批。裁定后重新生成预览，旧批准不得沿用。

## 迁移、消费者与逆序恢复

以下批次只用于隔离准备及未来同一维护窗口内的顺序。全部正式读写保持暂停，禁止分库提前开放、并行双写或新旧模型混读。每批先核对前一批验收和输入指纹。失败只回退已执行部分，按 6 → 1 逆序，批内倒序。没有写入的检查无需恢复。

| 批 | 迁移次序、入口与验收 | 失败恢复范围 |
| --- | --- | --- |
| 1 | 固定各库、元库、工具和绑定来源完整提交，验证备份。对照 [模型](../../../modules/knowledge/ontology/model/schemas/)、章节解析、统一校验、[实体模板](../../../modules/knowledge/instance/document/assets/entity-template.md)与 [导航模板](../../../modules/knowledge/indexing/navigation/assets/)。先准备隔离版本，拒绝混版 | 恢复本批工具、Schema 和模板版本，保留原备份及失败证据 |
| 2 | 按 kn-tag、kn-extract、kn-distill、kn-archive 核实来源和原文。先企业 BD、授权、EC、BS、BI，再各业务库 BSD、DC、BP 位置、EP、EI、集成和 PL。补齐已验收主定义，再处理引用 | 先撤集成和跨库引用，再恢复业务、企业章节和本批归档增量。仅按路径、二级标题锚点和已选原文唯一匹配结清，保护未选及后来追加内容 |
| 3 | 系统先核对 BC、UC、PD、SYS、APP、MS、AC、DB，再到应用 AS、API、DS、MW、CMP。同步核实所有入边及依赖登记 | 先应用、后系统，逆向还原本批限定身份、条款、链接和双边登记 |
| 4 | kn-build 与[章节构建](../../../modules/knowledge/authoring/production/build/chapters.py)从空目录重建。统一校验后 kn-index 同快照生成实体、反向关系、README、INDEX-GUIDE 和索引。对比完整身份、属性、关系、条款、原文、证据及人工区，改写双向审查，移章身份不变，重跑零差异 | 先恢复索引、导航块和反向关系，再恢复受控实体、清单与锚点。未完成归档保留接续状态 |
| 5 | kb-install 在空库验证模板、模型指纹、样例隔离。kb-upgrade 对旧库预览来源、路径与基线差异，复核 kb-link 和 kb-reset 保护范围。经另批授权才可统一切换 | 逆序恢复实际变更的版本标记、配置、受管结构和登记，保留未知文件、预登记和槽位 |
| 6 | 正式读写入口、[统一校验](../../../modules/knowledge/instance/cli/scripts/validate-knowledge.sh)、kn-ontology、查询及导出复验。按上表走查 process_activity、capability_extensions、identity_contract、platform_supply、system_delivery。核对四层版本、发布标记及不可见范围 | 保持窗口关闭，停用本批导出或查询指针。按前序批次恢复后，复跑旧读写与查询验收 |

**切换前记录。** 先取得迁移和恢复批准，明确执行人、恢复人和最终验收人。全部库可达后冻结读写，复读各正式分支、来源提交、模型指纹、身份与双边登记。来源漂移、未纳入计划的修改或[事实门禁](../../../modules/knowledge/authoring/contracts/write-as-fact.md)未通过时停止。逐库备份原文、实体、人工区、配置、槽位目标、基线和未跟踪受控文件，在隔离副本试还原。按批号记录库、路径、动作、写前与写后内容哈希、类型、权限、修改时间、备份定位和批准的差异。新增和移除记录缺席状态，移动记录两端。实际差异超出批准清单立即停。

**恢复判据。** 任一必要验收失败、身份不明、失联或缺证即阻断。只处理本批实际写入日志。逐项核验备份和现场，已等于写前状态则跳过，仅等于本批写后状态才可按批准逆操作恢复。外改、异物或记录不符时停止覆盖、保留现场并交责任方裁决，禁止整仓重置、整树覆盖或清理批外内容。中断后重读同批记录再核验。恢复后重新比对全部文件、身份、有效引用、登记、模型与基线，再跑 I02 和 I03。全体通过并由验收人确认才可恢复读写。

## 隔离验证记录

2026-12-30 UTC，Python 3.12.11，在持有上述 Git 对象的工作树根运行。清单专项 3 项、相关回归 19 项通过。

```bash
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=agent TMPDIR="$PWD"
python3 -B -m unittest discover -s agent/dev/migrations/business-kb-redesign -v
python3 -B -m unittest -v \
  agent.modules.knowledge.ontology.model.tests.test_target_contract \
  agent.dev.integration.test_migration_registry \
  agent.dev.integration.test_order_journey_13.OrderJourney \
  agent.dev.integration.test_identity_migration_02.MigrationTests.test_partial_scope_and_unresolved_hosts \
  agent.skills.kb-upgrade.tests.test_federation.Federation.test_index_ahead_of_ref_outage_external_edits_and_retry \
  agent.dev.integration.test_build_chapters.Chapters.test_committed_library_build_and_repeat \
  agent.dev.integration.test_build_chapters.Chapters.test_moved_split_duplicate_and_broken_reference \
  agent.dev.integration.test_build_chapters.Chapters.test_guard_external_changes_omissions_and_untracked_collisions
```

- [专项检查](test_preflight.py)对固定提交比对身份与引用位置。I02 在临时副本向 BP、PL 追加演练标记，备份并比对写前、写后和恢复指纹。PL 恢复原状，后来修改的 BP 连续两次拒绝回退，批外 README 外改保持原样。保留冲突即暂停，未将此情形计为整批恢复。
- I02 既有四库演练在业务库索引写入后中断，验证权限或内容外改、系统库不可读时拒绝覆盖。夹具恢复可核验状态后，再次中断回退并重启，最终四库内容与初始快照一致。另验旧章节构建、同输入重跑、移章及冲突保护。只证明隔离样本，不证明全联邦无损。
- I03 隐藏技术服务库时，交易仍可查到 TC，`PL-PLATFORM-EXAMPLE` 未解析。加入技术服务夹具后可从该 PL 反查交易 PL。订单走查覆盖四层承接及模拟回执，缺企业和系统的旧版预览报告两库遗漏并阻断。没有验证生产运行、真实联邦完整性或 45 类全量重建。安装升级实网切换与发布未执行。
