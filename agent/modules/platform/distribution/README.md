# Agent 分发

三个包共用 [Packaging](../../core/development/packaging/README.md) 的清单和契约区间。每行仅列直接模块依赖。

| 包 | 直接依赖 | 公开职责 |
| --- | --- | --- |
| [Resolution](resolution/README.md) | Packaging | 正式来源、候选、联合求解、精确锁与复现 |
| [Installation](installation/README.md) | Resolution、Packaging、Foundation Filesystem | 校验制品、规划环境、激活、恢复、离线卸载 |
| [Publishing](publishing/README.md) | Resolution、Installation、Packaging | 构建、组合验收、发行记录与交付 |

## 四个入口

- [安装](../../../skills/agent-install/SKILL.md)选择新根或按原组合重装补缺。事务失败先核验内部恢复。
- [升级](../../../skills/agent-upgrade/SKILL.md)复用求解和安装。第三方适配留在技能内，逐源授权，失败保留现场。
- [卸载](../../../skills/agent-remove/SKILL.md)只读本机锁、环境记录和实物即可预览。即使来源不可用，也能撤销显式根并保留共享依赖。
- [发布](../../../skills/agent-publish/SKILL.md)须显式选择。组合验收和发行端写入需要独立授权，记录、Tag、推送分别核权。

[根引导](../../../../bootstrap.sh)启动[内部编排](../../../bootstrap.py)。`both` 先装 Agent 再初始化知识库，第二阶段失败后核对身份、目标、锁与实物再接续。[知识库分发](../../knowledge/distribution/README.md)单独管理库版本、备份和验收。
