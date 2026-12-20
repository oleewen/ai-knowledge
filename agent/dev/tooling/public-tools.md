# 正式工具迁移示例

04–07 各自在所属包的 manifest.yaml 同时声明 exports 与 distribution.include。以包名和导出键识别入口，源码与隔离树各自解析同一导出。保留一份实现，旧命令转发参数、标准流和退出码。08 统一切换安装和解析，切换前保留现有物化路径。

| 项目 | 会话引用扫描器 |
| --- | --- |
| 负责人 | Foundation 脚本包维护者 |
| 公开导出 | [core/foundation/scripts/lib](../../modules/core/foundation/scripts/lib/manifest.yaml) 的 forbidden_file_refs |
| 源码与安装 | 包内 forbidden_file_refs.py，安装映射到 scripts/lib/forbidden_file_refs.py |
| 旧入口 | [Python 转发器](tools/forbidden_file_refs.py)，安装映射到 scripts/tools/forbidden_file_refs.py |
| 消费者 | [外层校验](tools/forbidden-ref-outer.sh)、[隔离夹具](../testing/forbidden-file-refs/test-lib.sh) 和兼容测试 |
| 回退 | 调用外层校验时设置 AGENT_LEGACY_TOOL_ENTRY=1，取消后直连导出。仅切换路径，导出缺失须恢复匹配版本的包 |
| 退出码 | 0 通过，1 违规，2 缺导出或扫描失败 |
| 兼容期限 | 暂定保留至下一主版本 2.0 评审，核对引用和调用日志后再决定退役 |

在仓库根执行 `bash agent/dev/testing/run.sh --suite forbidden-file-refs`。以[入口对照测试](../testing/forbidden-file-refs/cases/18_public_export.sh)为样本，在独立消费仓比较成功与失败结果，再移走夹具导出并替换为可观察的命令，验证缺失诊断和透明转发。
