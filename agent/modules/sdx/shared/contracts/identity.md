# IDEA-ID

需求链统一标识：格式 `*-{YYMMDD}-{主题slug}` 中的 `{YYMMDD}-{主题slug}` 段。

各阶段类型前缀示例：`SOLUTION` / `ANALYSIS` / `REQUIREMENT`（目录）/ `PRD` / `ASD` / `FUNCTION` / `DSD` / `TDD` 等。阶段目录落点见 [modules/knowledge/instance/contracts/storage.md](../../../knowledge/instance/contracts/storage.md)。

功能规约文件名 `FUNCTION-{IDEA-ID}-{N}-<归属标签>.md`，落点 `{DOC_DIR}/requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/specs/`；归属标签由 `{APP}` 与 `{MS}` 的 slug 组成，可含连字符，须在文档内标注来源实体 ID。反解以最右纯数字段 `N` 为锚：其前为 `IDEA-ID`（可含连字符与数字），其后按当前可读 APP/MS 实体动态派生标签解析；标签冲突、上下文缺失或来源未核实时停止；`MS` 与 `APP` 同名时省略 `{MS}`，`MS` 以 `APP` 为前缀时只写去掉该前缀的增量后缀。
