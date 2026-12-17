# 测试环境与入口

先创建仓内环境，不改全局 Python：

```bash
bash agent/dev/testing/bootstrap-env.sh
```

之后从仓库根执行：

```bash
agent/dev/testing/run.sh --quick
agent/dev/testing/run.sh --full
agent/dev/testing/static-check.sh
agent/dev/testing/env.sh --doctor yaml pytest hypothesis rdflib pyshacl owlrl pyparsing
```

- `run.sh` 在 Bash 3.2 启动时自动切换到 Bash 5+，并在有 `.venv` 时使用 Python 3.12。
- `static-check.sh` 检查全部受管 Shell 的 `bash -n`、Python 语法和 YAML；不写 `__pycache__`。
- 集成测试的 Bash/Python 查找统一由 `agent/dev/integration/support.py` 提供；测试夹具复制元库时使用 `copy_meta_tree()` 保留软链。
- CI 入口和本地入口使用同一份 `requirements.txt` 与 `env.sh`。
