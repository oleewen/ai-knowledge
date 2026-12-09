# 脚本维护与验证

日常运行只需 [工作流](workflow.md)。修改代码或排查兼容性时再读本页。

## 代码职责

| 文件 | 职责 / 调用方 |
| --- | --- |
| [okf-refresh.sh](../scripts/okf-refresh.sh) | `refresh` 编排：frontmatter → 本地 validate；支持 `--dry-run` |
| [okf-build.sh](../scripts/okf-build.sh) | 用户 build 入口：SQLite → INDEX-GUIDE 佐证块 → AGENTS 优先规则块 |
| [okf_build.py](../scripts/okf_build.py) | 包装层 Python 实现与稳定 JSON 输出 |
| [okf-validate.sh](../scripts/okf-validate.sh) | 本地统一核心校验入口；只读 |
| [okf-index](../scripts/okf-index) | 内部纯 SQLite 索引、查询与本地+官方 validate 入口 |
| [okf_index/](../scripts/okf_index/) | 扫描、分类、SQLite、图、查询、trust、契约块与校验适配 |
| [resolve-okf-paths.sh](../scripts/resolve-okf-paths.sh) | 从 `.docsconfig` 解析 knowledge 默认路径、脚本树和仓库根 |
| [inject_frontmatter.py](../scripts/inject_frontmatter.py) | 为治理 Markdown 注入 OKF frontmatter |
| [artifact_checks.py](../scripts/artifact_checks.py) | frontmatter 写入路径安全检查 |
| [validate_bundle.py](../scripts/validate_bundle.py) | OKF 适配层：结构、身份、关系、普通 Markdown 链接与跨层 HTTP |
| [okf_lib.py](../scripts/okf_lib.py) | 共享 bundle/实体路径与 frontmatter 工具 |
| [okf_cross_layer.py](../scripts/okf_cross_layer.py) | 跨层链接解析与联邦路径工具 |
| [okf_parent.py](../scripts/okf_parent.py) | `docs-link --rewrite-http` 的父链辅助入口 |

历史或一次性工具：`bootstrap_system_entities.py`、`bootstrap_company_entities.py`、`relocate_flat_tree.py`；不进入日常 refresh。

## 测试

- `bash agent/scripts/tests/run.sh --suite docs-okf`（含 `tests/test_build_contract.py` 的 build 契约与双索引佐证）
- `bash agent/scripts/tests/run.sh --suite okf`
- `bash agent/scripts/tests/run.sh --suite knowledge-validation`
- `bash agent/scripts/tests/run.sh --suite docs-build`
- `bash agent/scripts/tests/run.sh --suite docs-indexing`
- `bash agent/scripts/tests/run.sh --suite docs-link`
