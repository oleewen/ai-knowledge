# installation · 安装、事务与卸载（目标态）

> **定位**：环境隔离、平台入口、文件归属与不可变计划；预览与执行共用计划，整批事务恢复与受控卸载。`model/ environments/ layout/ platforms/ mapping/ ownership/ planning/ materialization/ activation/ transactions/ recovery/ removal/ verification/ interfaces/ tests/`。
> **边界**：保护未受管、手改与历史归属不明资源；不隐式跨环境补依赖；不更改知识库内容或联邦跨仓数据协议。

旧知识库重置仅支持只读预览。重置请使用 `kb-reset` 重新预览并核准。

## 文件级目标目录树

```text
agent/modules/platform/distribution/installation/
├── README.md        # 边界、目录树、公开接口与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── model/           # 环境/归属/事务/计划模型
├── environments/    # 用户/项目/自定义环境标识与工作区绑定
├── layout/          # modules/skills 与源码同构、单份生效资源
├── platforms/       # 平台入口适配（优先受管真实软链）
├── mapping/         # 文件级路径/权限映射与摘要核验
├── ownership/       # 包和文件归属、共享一致声明
├── planning/        # 不变计划、零写入预览、冲突检查
├── materialization/ # 隔离暂存、备份与日志
├── activation/      # 激活与提交状态
├── transactions/    # 整批事务（文件、入口、配置、锁、归属）
├── recovery/        # 捕获失败整批恢复；强制中断保留现场
├── removal/         # 卸载/清理（保留共享依赖与用户文件、幂等）
├── verification/    # 安装后校验
├── interfaces/      # 公开 API
└── tests/           # 失败注入、回滚/重试、共享资源、卸载、幂等
```

## 公开操作与恢复

- 仅执行已授权的文件级计划：零写入预览 → 环境互斥/共享目标冲突检查 → 复核 → 隔离暂存/备份/日志 → 激活 → 验收 → 提交状态。
- 可捕获失败逆序恢复文件、入口、配置、锁和归属并复验；强制中断保留现场，由操作者核对后恢复，恢复失败阻断冲突写入；自身升级使用隔离执行环境。
- 文件、平台入口、配置、精确锁与归属同受管事务；卸载/清理保留共享依赖及用户文件，重复操作幂等。
- 平台适配器优先受管真实软链；仅按声明转换引用及权限并核验原始与落位摘要。

## 依赖与验收

- 依赖 Packaging、Foundation、`resolution` 精确锁/计划；不依赖 Upgrade/Publishing/Skill/`dev/`。
- 验收：零写入预览、文件级归属、共享目标冲突、可捕获失败整批恢复、强制终止后显式恢复、重试幂等、共享资源卸载保护；可点击链接仅指向现存文件。
