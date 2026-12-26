# 正式工具迁移示例

04–07 各自在所属包的 manifest.yaml 同时声明 exports 与 distribution.include。以包名和导出键识别入口，源码与隔离树各自解析同一导出。保留一份实现，旧命令转发参数、标准流和退出码。安装器从正式包导出生成兼容路径，源码不依赖研发目录。

## 知识校验与证据

知识实例 CLI 维护者负责[实例包](../../modules/knowledge/instance/cli/manifest.yaml)的 validate、validate_python、evidence、evidence_reader、upgrade 和 ontology_profile。本体 CLI 维护者负责[本体包](../../modules/knowledge/ontology/cli/manifest.yaml)的 validate 和 scripts。两包在源码与安装树均使用清单内相对路径。

- [知识校验](tools/validate-knowledge.sh)和 [Python 命令](tools/validate_knowledge.py)供知识维护与安装检查使用。[本体校验](tools/validate-ontology.sh)供本体维护者使用。0 通过，1 失败，2 未完整执行，本体用法错误返回 3。规则摘要取实际使用的 v2 模型，历史演练显式传入冻结样本。
- [证据命令](tools/knowledge-evidence.py)保留 SKIP 和退出码 0。联邦写入读取 evidence_reader 的 scan，升级检查调用 upgrade 的 check。将实例包 scripts 加入 Python 搜索路径后从 knowledge_validation.evidence 和 knowledge_validation.upgrade 导入。旧包名继续转发，写入计划归联邦包。
- 切换前保留旧命令，缺导出时恢复匹配版本的包。暂定 2.0 复核消费者和调用日志后评估退役。执行 [knowledge-validation 入口对照](../testing/knowledge-validation/test_public_validation.py)覆盖清单物化、只读和缺失诊断。
