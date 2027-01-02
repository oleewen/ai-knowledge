# 安全读写 YAML

从 `modules.core.foundation.common.yaml` 导入 `loads`、`dumps` 和 `YamlError`。将安装树根加入 Python 搜索路径，避免把 `common/` 放在顶层遮蔽第三方模块。

调用读写接口时需要环境提供 `PyYAML>=6,<7`。导入本包不检查依赖，也不会自动安装。包发布版本见 [清单](manifest.yaml)，调用方按 API 契约 1.0.0 声明最低版本。

- `loads(source, *, string_keys=False)` 接收字符串或 UTF-8 字节。按 SafeLoader 解释单文档，保留别名和无冲突合并，拒绝构造后相等的映射键。启用字符串键限制后逐层检查。空输入返回 None，字段、版本、权限和空值语义由调用方校验。
- `dumps(data, *, allow_unicode=True, sort_keys=False)` 默认按原序输出 Unicode 文本，使用 LF 并保留末尾换行。重新序列化可能改变注释和引号。涉及签名时先核验原始字节，调用方负责换行风格和正文边界。
- `YamlError` 提供 category 和从 1 起算的 line、column。无法定位时坐标为 None。诊断不包含输入正文。
