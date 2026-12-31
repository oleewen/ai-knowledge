# 知识库分发

[kb-init](../../../skills/kb-init/SKILL.md)、[kb-link](../../../skills/kb-link/SKILL.md) 与 [kb-migrate](../../../skills/kb-migrate/SKILL.md) 共用[一个包](manifest.yaml)。包清单的版本只决定工具依赖；库身份与关系保存在各库根 `knowledge.yaml`，不记录 Agent 版本、发布基线、绝对路径、缓存或同步状态。

## 入口

- [lifecycle.py](lifecycle.py)：读取和校验 `knowledge.yaml` 最小元数据、按当前目录选择唯一库、生成授权摘要，并提供旧结构标记检测。只读取历史结构元数据，不创建旧结构。
- [initialization.py](initialization.py)：仅创建或补齐 `knowledge.yaml` 与 `README.md`。预览确认、范围变化失效、冲突和旧结构停止，正文不覆盖。
- [resolution.py](resolution.py)：按已登记仓库、目录与本地 `WORK_SPACE` 定位库副本并复验身份；读取远端默认分支或显式提交时保留实际提交证据，来源不可用不静默降级。

## 验收与边界

- 运行无需旧发布点、槽位或安装基线；不提供独立知识库发布、重置、升级命令。
- 历史结构只读兼容供 `kn-index`、`kn-review` 与迁移入口使用；结构不兼容由 [kb-migrate](../../../skills/kb-migrate/SKILL.md) 转换，未知格式停止。
- 写入遵循共享文件事务、预览指纹与授权范围；不默认提交、推送、克隆或切换分支。
- 回归见 [resolution 测试](tests/test_resolution.py) 及三个 KB 技能自身 `tests/`。
