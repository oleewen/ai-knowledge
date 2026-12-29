# 知识库分发

四个 kb 技能共用[一个包](manifest.yaml)。包清单的版本只决定工具依赖。库版本由 Git 来源、四层 DESIGN.md 和发布提交共同确定。

## 入口

- [installation.py](installation.py) 提供空库初始化、已有工程播种、分级重置和隔离恢复核验。新库从最新发布提交读取模板。重置按原发布提交补缺。`generated` 只恢复缺失的 INDEX-GUIDE.md，`structure` 再补齐受管 README、DESIGN 及缺失的空 TODO 与建联清单。拒绝 `full` 重置。
- [publishing.py](publishing.py) 选择及发布四层版本。首次新发布的提交正文写入唯一的 `KB-Cutover: 1`，首父链上的该提交划定新历史。发布标题采用 `docs-publish: version yyyy.MMdd.N`。显式指定日期，当日从 1 递增。缺少边界时日常选版不返回历史同形标记。
- [upgrade.py](upgrade.py) 按库预览、应用及验收。旧库须从原来源核实版本和完整提交。只在核验旧提交时识别改名前的 solution 和 company 目录。应用前将文档和配置备份到库旁的独立目录。验收前保留原版本，验收摘要绑定本批文件与身份。验收失败时只恢复本批未外改项。全量和增量都保留本地定制，上游删除只列入 `retained_removed`。双方异改用 Git 三方合并，文本冲突或缺少语义复核时阻止应用。
- [library.py](library.py) 读取提交模板、配置与实例快照。[入口文件](__init__.py) 标识 Python 包。
- [批次命令](cli/docs-upgrade.sh) 使用 [来源](cli/lib/source.sh)、[扫描](cli/lib/scan.sh)、[实体](cli/lib/entity_align.py)和[需求](cli/lib/requirement_align.py)规则生成批次。仅支持预览与列版本。[batch.py](batch.py) 只核对基线。[旧写入入口](cli/lib/apply.sh)拒绝写入。升级须经 [kb-upgrade](../../../skills/kb-upgrade/SKILL.md) 重新预览、核准、应用与验收。[兼容检查](upgrade-compat.py) 调用 Instance 导出。
- [消费者回归](tests/test_consumer.py) 在临时 Git 库验证数字选版和基线拒绝。四个技能的 tests 目录覆盖生命周期命令。

## 验收与恢复

章节、overview、ADR、阶段材料、未迁实体、未知文件、TODO、身份、联邦、槽位及本地配置均受保护。验收只推进预览批准的内容或模型基线。内容发布点变化时同步 DESIGN 版本元数据。工作区脏、忽略路径冲突或来源失效时停止。

先核对预览摘要、实例身份及备份，再按库验收正文、槽位与受管结构。错误的批准摘要不执行操作。中断后先通过 Foundation 文件事务的 recover 核实现场，遇外改停止。旧平台文件和共享清单切换由集成阶段处理。

## 候选分发与联测

[导航范围](navigation.py)限定 11 条路径。旧元库的导航包含样例和外部依赖，按本层生成独立入口。新库记录内容发布点和候选模型依据。仅含层目录的发行源使用工具随附的 definitions 模型，记录 bundled 和模型摘要。已有库若缺少模型版本，须先核实。

[模型比较](model.py)按来源提交读取 definitions.json。兼容变化只接收可省略的新字段、可选关系或契约内容未变的版本更新。受影响时复用构建包公开的 chapters 入口，按消费库提交重新解析并生成预期字节。升级只读验证独立输出目录。详见[升级工作流](../../../skills/kb-upgrade/references/workflow.md)。

在集成树根运行 `python -B agent/modules/knowledge/distribution/tests/verify_chapters.py`。分树联测可加 `--model-agent` 和 `--build-agent` 指定候选 agent 目录。[联测](tests/verify_chapters.py)只在临时副本内模拟新版本，检查旧提交、外改和回滚。
