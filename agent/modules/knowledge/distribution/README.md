# 知识库分发

四个 kb 技能共用[一个包](manifest.yaml)。包清单的版本只决定工具依赖。库版本由 Git 来源、四层 DESIGN.md 和发布提交共同确定。

## 入口

- [installation.py](installation.py) 提供空库初始化、已有工程播种、分级重置和隔离恢复核验。新库从最新发布提交读取模板。完整重置须给出独立备份与覆盖授权，按实例原基线重建。
- [publishing.py](publishing.py) 选择及发布四层版本。首次新发布的提交正文写入唯一的 `KB-Cutover: 1`，首父链上的该提交划定新历史。发布标题采用 `docs-publish: version yyyy.MMdd.N`。显式指定日期，当日从 1 递增。缺少边界时日常选版不返回历史同形标记。
- [upgrade.py](upgrade.py) 按库预览、应用及验收。旧库须从原来源核实版本和完整提交。只在核验旧提交时识别改名前的 solution 和 company 目录。应用前将文档和配置备份到库旁的独立目录。验收前保留原版本，验收摘要绑定本批文件与身份。来源或身份校验失败时回退本批受管文件，遇受管文件外改保留现场。
- [library.py](library.py) 读取提交模板、配置与实例快照。[入口文件](__init__.py) 标识 Python 包。
- [批次命令](cli/docs-upgrade.sh) 使用 [来源](cli/lib/source.sh)、[扫描](cli/lib/scan.sh)、[实体](cli/lib/entity_align.py)和[需求](cli/lib/requirement_align.py)规则生成批次。[骨架处理](cli/lib/apply.sh)在副本中执行，[batch.py](batch.py) 通过 Foundation 事务写入，不推进基线。[兼容检查](upgrade-compat.py) 调用 Instance 导出。
- [消费者回归](tests/test_consumer.py) 在临时 Git 库验证数字选版和基线拒绝。四个技能的 tests 目录覆盖生命周期命令。

## 验收与恢复

先核对预览摘要、实例身份及备份，再按库验收正文、槽位与受管结构。错误的批准摘要不执行操作。中断后先通过 Foundation 文件事务的 recover 核实现场，遇外改停止。旧平台文件和共享清单切换由集成阶段处理。
