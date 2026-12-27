# TODO-LIST53=2 

> 烤干未闭合代办（**仅元仓**仓根）。下游四层见 `{DOC_DIR}/TODO-LIST.md`。契约见 [grilling.md § TODO-LIST](agent/modules/core/collaboration/contracts/grilling.md#todo-list)。勾销即删；无代办时保留本空壳。变更溯源用 git；索引增量锚点 ∈ 目标 `INDEX-GUIDE.md` 内 `<!-- sdx-indexing:indexing_finished_ms=... -->`。
> **已烤条目内的表与路径 = 落地必遵**。未烤条目不得按本文件臆造切分。

## 开放代办

### 四层样例核验

- [ ] 接入真实联邦后，按登记链核对身份唯一性、入边和反向关系。四层模板只登记元库。[隔离测试](agent/dev/integration/test_knowledge_freshness.py)使用临时父链，结果仅适用于同仓样例。
- [ ] 对照创建接口响应字段与订单主键映射，确认记录标识是否等同订单号。
- [ ] 对照[应用技术台账](application/knowledge/technical/README.md)核实 MW-CACHE、MW-EXAMPLE、CMP-EXAMPLE 的运行版本、配置来源、部署、质量要求、监控、告警、诊断、回滚和恢复依据。[技术章节](application/knowledge/technical/chapters/technical-middleware.md)中的 800 毫秒超时、600 秒缓存寿命以及[组件记录](application/knowledge/technical/MW-EXAMPLE/CMP-EXAMPLE.md)中的版本坐标均为样例信息。缓存寿命超出样例上限 300 秒，需分别核对生效配置、新键及存量键。

### 四层治理设计后续实施

按[四层知识库概要设计](DESIGN.md)对齐下列契约与工程能力。各项尚待实施和工程验证。

- [ ] 知识写入门禁。区分同范围的事实矛盾与已核实的运行偏差，核对各自的写入条件。
- [ ] 目录布局。对齐四层逻辑库的治理区、物理布局及其与长期知识、ADR 和阶段材料的边界。
- [ ] 治理元模型与模板。细化 ASSESSMENT、GAP 的字段、标识、生命周期与记录模板。
- [ ] 时间、适用范围和证据。定义生效、核实、记录时间及版本、范围、证据效力和失效条件的表达。
- [ ] 跨库引用。定义治理侧定位、引用解析、权限范围和反查，并验证历史定位。
- [ ] 工具能力。补齐评估快照、治理查询、按影响复评和知识一致性检查。
- [ ] 样例与自动化验证。补齐四层样例，覆盖通知去重、例外、关闭、历史复核及证据缺失。
