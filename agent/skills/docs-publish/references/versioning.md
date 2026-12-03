# 版本规则

> 版本计算与发布标记 SSOT（`*-spec` 类）。主线见 [workflow.md](workflow.md)；授权见 [gates.md](gates.md)。

`docs-publish` 只维护四层 `DESIGN.md` 的发布版本。脚本通过共享库
[`agent/scripts/lib/version.sh`](../../../scripts/lib/version.sh) 解析和比较版本；不要在技能正文或其他技能中复制解析实现。

该版本表示四层统一内容发布点，不表示消费库真实实体已完成迁移，也不代替格式或工具兼容检查。消费库升级须按 [docs-upgrade 兼容检查](../../docs-upgrade/references/workflow.md#兼容检查短) 分项报告；不能仅凭版本号相同认定整库兼容。

## 版本计算

目标格式为 `yyyy.MM.dd`（例：`2026.11.20`）。每天最多发布一次。

| 当前状态 | 新版本 |
| --- | --- |
| 四层为旧格式 `YY.MM.DD` 或 `YYYY.MMdd.patch`，归一化日期不晚于当天 | 当天 `yyyy.MM.dd` |
| 当前版本（规范形）早于当天 | 当天 `yyyy.MM.dd` |
| 当前版本（规范形）等于当天 | **停止**；同日不可再次发布 |
| 归一化后日期晚于当天 | 停止，核实版本或系统日期；不降低版本 |

四层 `DESIGN.md` 的 `version` 必须存在；解析后必须完全一致。缺失、格式非法或层间不一致时，发布停止。

读写兼容：历史 `YY.MM.DD` / `YYYY.MMdd.patch` 可读可比较（归一到 `yyyy.MM.dd`，忽略 patch）；新发布只写入 `yyyy.MM.dd`。

## 发布标记

正式提交 subject 固定为：

```text
docs-publish: version yyyy.MM.dd
```

`/docs-upgrade` 通过共享版本库按该 subject 识别模板发布边界，因此不要手工改 subject，也不要用普通提交替代发布提交。此机器格式是 [Git 提交语言规则的窄例外](../../../rules/coding/git-guidelines.md#正式发布标题例外)，不扩展为普通英文提交许可。

发布 body 使用中文，列出上一版本、发布版本和发布文件；版本号及文件路径保留原值。正文不参与发布点识别，语言调整不改变历史发布兼容性或发布授权门禁。

查询和候选发布版本均经共享库规范化后比较，非法版本不匹配。同日多个历史 patch 发布提交归一为同一日期时，在指定 revision 的既有 Git 日志遍历顺序中取首项；未指定 revision 时沿用 `--all`。最高发布版本按日期判断，不按提交先后判断。
