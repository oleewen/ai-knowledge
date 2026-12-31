# Federation 联邦模块（1 包，目标态）

> **定位**：知识库身份、层级、关系元数据、跨库定位、只读校验与历史结构迁移；作为单个独立发布包。现行契约见 [contracts/federation.md](contracts/federation.md)。
> **边界**：默认离线，通过公开模块与实例接口核验目标身份；不反向依赖 Skill/`dev/`；不解析或改写知识正文业务事实。

## 文件级结构与职责

```text
agent/modules/knowledge/federation/
├── README.md            # 包边界、结构、交接与验收
├── manifest.yaml        # 身份/版本/公开导出与分发闭包
├── relationships.py     # knowledge.yaml 关系预览、授权写入与只读状态
├── migration.py         # 旧 .docsconfig/knowledge-links 到 knowledge.yaml 的无损迁移与回退
├── contracts/           # 现行契约
├── links.py / checks / topology / entity_refs / *_impact.py
│                        # 跨库链接生成、只读校验、拓扑与影响分析
├── manifest/ / slots.py / operations/ / src/operations.py
│                        # 历史结构读取与兼容保留；不作为新写入路径
├── identity_contract.py / identity_migration.py / identity_handoff.py
│                        # 身份契约、历史预览与交接
└── tests/               # 关系、迁移、校验与历史兼容测试
```

## 身份、关系与定位

- 每个知识库根使用 `knowledge.yaml`：`schemaVersion: "1.0.0"`、稳定 `id`（`KB-<UUID>`）、`name`、`layer` 与可选 `parent`/`children`/`references`。关系引用只含 `id`、`repository`、`directory`。
- `parent` 至多一条且须为相邻上层；`parent` 与 `children` 双边声明匹配才生效，禁止自关联、归属环与声明冲突。`references` 只由消费库单边声明，不改变归属、不要求对方回写、不建槽位、不进入上行蒸馏树。
- 库定位按仓库 + 目录复验实际身份：同仓 `local` 直接定位；远端在 `WORK_SPACE` 匹配唯一副本，未找到需确认克隆，多副本报告歧义。正式快照读取远端默认分支已提交内容并记录实际 commit，不切换用户分支或覆盖工作区。
- 库身份、层级与关系不记录 Agent 版本、发布基线、绝对路径、缓存或同步状态；日常路径由输入库目录与配置解析。

## 写入与失败恢复

- `relationships` 先只读 `view`，再生成不可变预览与授权摘要；`apply` 仅在摘要、范围与基线一致时写入。`side` 显式选择单边，默认双边归属写入要求双方声明一致。
- 每库写入前复核读取基线，原子替换 `knowledge.yaml` 并保留权限位；多库按顺序逐个提交，不做跨库事务或统一锁。部分失败保留已写一侧并返回 `written`/`failed`，不记操作日志、不自动回滚；先重新核对再仅处理未写一侧。
- `migration` 只映射已知旧结构，保留正文、稳定身份与非 KB 配置；备份和批次记录存于仓库 Git 元数据目录。执行前批准摘要，失败或中断只回退本批未被后续修改的文件，外改保留并报告；未知结构或版本停止。

## 历史兼容与迁移

- 历史 `.docsconfig`、`knowledge-links.yaml` 与槽位结构仅由只读校验、索引、提炼、评审与 [kb-migrate](../../../skills/kb-migrate/SKILL.md) 读取；不创建、补齐或修复旧槽位。
- 新流程不提供独立安装、重置、升级或发布命令；历史发布基线只作为迁移来源信息，不成为新库运行时依赖。
- 迁移完成标准：旧清单移除或仅剩非 KB 配置，新 `knowledge.yaml` 身份与关系可验证，正文与引用不变；回退验证可恢复原结构且不覆盖外改。

## 版本、依赖与验收

- 包、清单与迁移记录格式、契约分别管理版本；校验器只读汇总，禁止反向调用写入。
- 直接依赖 `core/foundation/scripts/lib`、`core/foundation/common/filesystem`、`knowledge/ontology/model`、`knowledge/ontology/query`、`knowledge/instance/identity`、`knowledge/instance/document` 与 `knowledge/distribution`。
- 验收：关系双边生效与单边不改归属、预览零写入、授权/基线变化拒绝、部分失败留写侧报告、迁移无损/未知停止/外改保留/选择性回退、历史只读兼容与消费者验证通过。回归见 [tests/](tests/) 及三个 KB 技能自身 `tests/`。
