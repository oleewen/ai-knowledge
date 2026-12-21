# 正式工具迁移示例

04–07 各自在所属包的 manifest.yaml 同时声明 exports 与 distribution.include。以包名和导出键识别入口，源码与隔离树各自解析同一导出。保留一份实现，旧命令转发参数、标准流和退出码。安装器从正式包导出生成兼容路径，源码不依赖研发目录。

| 项目 | 会话引用扫描器 |
| --- | --- |
| 负责人 | Foundation 脚本包维护者 |
| 公开导出 | [core/foundation/scripts/lib](../../modules/core/foundation/scripts/lib/manifest.yaml) 的 forbidden_file_refs |
| 源码与安装 | 包内 forbidden_file_refs.py，安装映射到 scripts/lib/forbidden_file_refs.py |
| 旧入口 | [Python 转发器](tools/forbidden_file_refs.py)，安装器直接从正式导出生成 scripts/tools/forbidden_file_refs.py |
| 消费者 | [外层校验](tools/forbidden-ref-outer.sh)、[隔离夹具](../testing/forbidden-file-refs/test-lib.sh) 和兼容测试 |
| 回退 | 调用外层校验时设置 AGENT_LEGACY_TOOL_ENTRY=1，取消后直连导出。仅切换路径，导出缺失须恢复匹配版本的包 |
| 退出码 | 0 通过，1 违规，2 缺导出或扫描失败 |
| 兼容期限 | 暂定保留至下一主版本 2.0 评审，核对引用和调用日志后再决定退役 |

在仓库根执行 `bash agent/dev/testing/run.sh --suite forbidden-file-refs`。以[入口对照测试](../testing/forbidden-file-refs/cases/18_public_export.sh)为样本，在独立消费仓比较成功与失败结果，再移走夹具导出并替换为可观察的命令，验证缺失诊断和透明转发。

## 知识校验与证据

知识实例 CLI 维护者负责[实例包](../../modules/knowledge/instance/cli/manifest.yaml)的 validate、validate_python、evidence、evidence_reader、upgrade 和 ontology_profile。本体 CLI 维护者负责[本体包](../../modules/knowledge/ontology/cli/manifest.yaml)的 validate 和 scripts。两包在源码与安装树均使用清单内相对路径。

- [知识校验](tools/validate-knowledge.sh)和 [Python 命令](tools/validate_knowledge.py)供知识维护与安装检查使用。[本体校验](tools/validate-ontology.sh)供本体维护者使用。0 通过，1 失败，2 未完整执行，本体用法错误返回 3。规则摘要取实际使用的 v2 模型，历史演练显式传入冻结样本。
- [证据命令](tools/knowledge-evidence.py)保留 SKIP 和退出码 0。联邦写入读取 evidence_reader 的 scan，升级检查调用 upgrade 的 check。将实例包 scripts 加入 Python 搜索路径后从 knowledge_validation.evidence 和 knowledge_validation.upgrade 导入。旧包名继续转发，写入计划归联邦包。
- 切换前保留旧命令，缺导出时恢复匹配版本的包。暂定 2.0 复核消费者和调用日志后评估退役。执行 [knowledge-validation 入口对照](../testing/knowledge-validation/test_public_validation.py)覆盖清单物化、只读和缺失诊断。
