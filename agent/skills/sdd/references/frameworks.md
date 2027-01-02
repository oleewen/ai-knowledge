# 框架发现、选择与迁移

只读核对项目说明、对话、活动产物和实际入口。目录只能提示历史，全局命令不能证明已初始化。只读当前适配页。

- [ToSpec](frameworks/tospec.md) 核对活动 Spec 和阶段入口。
- [Spec Kit](frameworks/speckit.md) 核对 .specify/、specs/ 和 feature 分支。
- [OpenSpec](frameworks/openspec.md) 核对 openspec/、changes/ 和 change 名。
- [自定义](frameworks/custom.md) 核对用户指定流程和工程声明。

## 新任务

按本次指定、项目默认、ToSpec 依次选择。仅列候选不算指定。缺件不静默切换或初始化。可提示保存本次选择，未确认不创建目录或写配置。

以项目根为 workspace，调用[配置模块](../scripts/lib/config.py)的 select_framework(workspace, requested=...)。仅在确认具体偏好后调用 save_preferences(workspace, changes, confirmed=True)。.sdd/config.yaml 为可选映射，仅接受 framework（tospec、speckit、openspec、custom）和 target_branch（本地短分支名）。读取已有配置和保存均需 PyYAML>=6,<7。各层键须为字符串且不得重复。更新保留未指定字段，按键排序，以 UTF-8 和 LF 重写，不保留注释。保存时按设备、inode、纳秒修改时间和 SHA-256 复核原件，缺件时仅排他创建。遇到外改或锁争用时停止，重新读取并确认。目标分支不授予合并权。配置无效时暂停依赖它的操作。

## 接续与迁移

从原记录和产物核实 current，传给 select_framework，项目偏好不覆盖原框架。证据不足先澄清。用户主动要求迁移时，即使原框架仍可用也受理。请求与 current 不同会停止自动选择，转入以下核对。

1. 比较入口、目录、权限与验收条件。列出原件版本、进度、证据到新产物的逐项映射、损失和回退办法。临时故障不触发迁移。
2. 未确认方案前不改旧材料、不写配置。确认后保留原件，在隔离副本验证映射和回退，核实版本、归属、前置和切换授权。冲突时停写，保留用户差异和其他单元成果。
3. 通过后才切换，按核实后的新记录接续。同一活动任务只用一版工具。迁移不改变项目默认。
