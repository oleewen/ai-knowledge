# 脚本维护与验证

日常运行只需 [工作流](workflow.md)。修改代码或排查兼容性时再读本页。

## 代码职责

| 文件 | 职责 / 调用方 |
| --- | --- |
| [okf-indexing.sh](../scripts/okf-indexing.sh) | `refresh` 编排：frontmatter → validate；支持 `--dry-run` |
| [okf-validate.sh](../scripts/okf-validate.sh) | 统一核心校验入口；只读 |
| [resolve-okf-paths.sh](../scripts/resolve-okf-paths.sh) | 从 `.docsconfig` 解析 bundle、仓库根与脚本树 |
| [inject_frontmatter.py](../scripts/inject_frontmatter.py) | 为治理 Markdown 注入 OKF frontmatter |
| [artifact_checks.py](../scripts/artifact_checks.py) | frontmatter 写入路径安全检查 |
| [validate_bundle.py](../scripts/validate_bundle.py) | OKF 适配层：结构、身份、关系、普通 Markdown 链接与跨层 HTTP |
| [okf_lib.py](../scripts/okf_lib.py) | 共享 bundle/实体路径与 frontmatter 工具 |
| [okf_cross_layer.py](../scripts/okf_cross_layer.py) | 跨层链接解析与联邦路径工具 |
| [okf_parent.py](../scripts/okf_parent.py) | `docs-link --rewrite-http` 的父链辅助入口 |

历史或一次性工具：`bootstrap_system_entities.py`、`bootstrap_company_entities.py`、`relocate_flat_tree.py`；不进入日常 refresh。

`okf_lib.OKF_RESERVED_NAMES` 继续包含 `index.md`，只用于防止 legacy 文件被误识别为实体，不代表恢复目录索引维护。

## 测试

- `bash agent/scripts/tests/run.sh --suite okf`
- `bash agent/scripts/tests/run.sh --suite docs-okf`
- `bash agent/scripts/tests/run.sh --suite docs-build`
- `bash agent/scripts/tests/run.sh --suite docs-indexing`
- `bash agent/scripts/tests/run.sh --suite knowledge-validation`
- `bash agent/scripts/tests/run.sh --suite docs-link`
