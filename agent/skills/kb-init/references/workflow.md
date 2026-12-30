# 执行步骤

1. 核实目标属于有远端的 Git 工作树，确认名称及 enterprise、business、system、application 四层之一。创建时必填 `--target`；省略时仅按当前位置选唯一已有库，歧义时询问目录。
2. 在技能目录运行 `python3 scripts/init.py preview --target /path/to/docs --name 业务库 --layer business`。展示 risk、target 和 files，不公开正文或远端凭据。
3. 按[门禁](gates.md)确认后将 preview 换为 apply，追加 `--approve` 和原 approval 值，其他参数不变。复跑预览，确认 files 为空。

首次写入生成 `KB-UUID`，保留 name、layer、schemaVersion（1.0.0），不记录安装基线。可选 parent 为单个引用，children、references 为引用列表；每项含 id、repository、directory。本操作不建立关系。
