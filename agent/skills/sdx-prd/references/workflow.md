# sdx-prd 工作流

停点见 [gates.md](gates.md)；误用见 [anti-patterns.md](anti-patterns.md)。先定位目标和上游，再按用户请求选择操作。

## 定位目标库

读取目标工程 `AGENTS.md`、`.docsconfig` 与索引，解析目标文档根 `{DOC_DIR}`；路径以目标工程为基准，不能套用技能安装仓配置。

| 目标库类型 | 处理 |
| --- | --- |
| `system` / `application` | 在本库 `requirements/` 写 PRD |
| `company` / `solution` / `meta` | 先定位实际承接的系统或应用库，再读其配置；不在当前库推造 `system/requirements/` |
| 路径、库类型未明 | 先从已有索引或建联查找；仍不明确时只询问缺失位置 |

层级约束见 [modules/knowledge/instance/contracts/storage.md](../../../modules/knowledge/instance/contracts/storage.md#sdd-与-knowledge_type)。跨库定位不自动授权安装、拉取或创建其他阶段产物。

## 参数向导

逐项补缺口；用户希望快捷进入时可用预设。已明确的信息不重复询问。

| 参数 | 确定方式 |
| --- | --- |
| 上游与 IDEA-ID | 读取已共识 `FEATURE-{IDEA-ID}.md`，核实本 MVP 的 FR、BR、优先级与排除范围 |
| `N` / `MVP-{N}` | 对齐 FEATURE 的阶段划分；多阶段不能自行选定 |
| 标题、当前段 | 用户指定优先；新建默认从 §1 开始 |
| `depth` | 默认 `standard`；`quick` 聚焦补段，`deep` 深化流程、异常与验收，不扩大 MVP |
| 操作与路径 | 新建、局部修订、显式重开或只读评审；核实实际目标文件及已有内容 |

生成正文或修改上游相关决策前，须对齐 FEATURE 当前 MVP；缺失时先转 `sdx-feature`，不以历史 ANALYSIS 或功能列表替代。只读评审可继续检查已有正文的结构、表达与可测性，明确哪些覆盖或一致性结论因缺上游而无法核实。

## 产物路径

`{DOC_DIR}/requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/PRD-{IDEA-ID}-{N}.md`

`id`、`parent`、`mvp_phase` 的对应关系见 [core-concepts.md](core-concepts.md)。目录不存在时仅创建已授权的目标目录。

## 终稿骨架初始化

| 请求 | 操作 |
| --- | --- |
| 新建 | 参数达标且获新建授权后，从模板建立标题、元数据和十一章骨架；未写节标「待补充」，不填业务猜测 |
| 局部修订 | 先读当前段与直接引用，只改确认范围；不重建骨架、不覆盖前文；旧稿缺章则报告影响 |
| 显式重开 | 用户明确指定已确认内容重写时，沿用其目标、范围与授权，按共享重开协议处理；不再索要相同确认，也不把它当作 F 的默认含义 |
| 只读评审 | 读取指定段及必要依据，输出位置、缺口、影响与建议；不改正文、自查勾选或其他文件，也不要求写前确认 |

骨架不是产品共识，不替代各段的写前意图澄清；占位不会自动获得验收通过。

## Section Cycle（指针）

当前段的澄清字段、语义停点见 [gates.md](gates.md)。写入前按 [modules/core/writing/contracts/simplify.md](../../../modules/core/writing/contracts/simplify.md) 组织内容；有两条以上真实产品路径时，在当前段内比选，不为凑方案虚构备选。

## 写后默认表

| 对象 | 默认烤干 | 强制停点 |
| --- | --- | --- |
| 各章节、单个 UC / US / AC / NAC | 必须，含受众维 A/B/C/E | 未确认的业务决策、角色/流程/验收口径变化、跨段依赖或前文回改 |

当前段收敛后，按共享协议给出 `C/M/G/F` 并停住；列出动作不代表自动推进。批量补齐仍遵守原有范围和前文保护。

## 整体验证与质量基线

逐项核对 [quality-checklist.md](quality-checklist.md)，保留 §11.3 的验收标准，仅将全部条件已核实的条目勾选；证据和检查结论另附。区分当前段完成、全稿结构通过与产品验收通过，报告未写章节、未决问题和脚本告警。

## 结构校验

从技能实际安装目录运行 `bash scripts/validate-prd.sh --help` 查看用法；仓内命令见 [SKILL.md](../SKILL.md#校验)。脚本只读，不承担写前门禁。

- `--file <path>`：相对路径按调用目录解析；可校验仓外文件，不要求 `.docsconfig`。
- 无参数：由共享 `docsconfig.sh` 解析当前工程，扫描 `{DOC_DIR}/requirements/PRD-*.md` 及子目录；没有目标时报告「未校验」。
- 依赖：Bash 5+、Python 3.8+（标准库）。仅无参扫描加载共享配置库。

| 退出码 | 含义 |
| --- | --- |
| `0` | 所检文件无结构错误；或扫描无目标，须结合结果区分 |
| `1` | 文档结构错误，须修正后重跑 |
| `2` | 参数、环境或读取失败，尚未完成校验 |

校验文首必需字段、身份一致性、十一章与关键小节的存在和顺序；忽略引用、代码块中的伪标题。文件位于标准 `REQUIREMENT-*/MVP-*` 目录时核对目录身份；自由路径仅校验文件与元数据。

frontmatter 仅支持模板所用的顶层标量与 `reviewers` 字符串列表，不是通用 YAML 解析器。内容告警提示人工复核；脚本不能证明 FEATURE 存在或已共识、FR 覆盖完整、验收可测、Mermaid 可渲染或用户已批准。
