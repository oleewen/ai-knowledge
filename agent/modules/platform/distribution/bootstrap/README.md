# bootstrap · 空环境引导（目标态）

> **定位**：最小启动入口取得预锁定运行资源，正式求解与安装复用公开能力；支持本地脚本、管道、本地元库、离线包与获准远程来源。`model/ launcher/ environment/ acquisition/ runtime/ configuration/ planning/ stages/{agent,knowledge,completion}/ orchestration/ recovery/ interfaces/ tests/`。
> **边界**：Launcher 生成可独立分发的根 `bootstrap.sh` 并验证一致性；Bash 5+ 仅检查启动前提、获取并核验引导资源，Python 负责正式编排；不隐式修改全局环境；不直接实现安装/求解规则。

## 文件级目标目录树

```text
agent/modules/platform/distribution/bootstrap/
├── README.md        # 边界、目录树、阶段契约与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── model/           # 引导资源/阶段/恢复模型
├── launcher/        # 根 bootstrap.sh 生成与一致性校验（独立分发）
├── environment/     # 环境探测与隔离
├── acquisition/     # 预锁定资源获取、核验（不需预装求解器）
├── runtime/         # 本地脚本/管道/本地元库/离线包/授权远程
├── configuration/   # 参数/指定配置/环境变量/默认值依次解析；旧参数薄适配、冲突澄清
├── planning/        # 整体预览（零持久化写入）与阶段计划
├── stages/agent/    # Agent 安装阶段（交 Installation）
├── stages/knowledge/# 知识库初始化（Federation self.id/layer、sources.meta、保护正文/既有身份）
├── stages/completion/# 联合完成与收尾校验
├── orchestration/   # 阶段编排（先 Agent 后知识库；失败阻断后续；接续）
├── recovery/        # 阶段失败保留现场与显式恢复
├── interfaces/      # 公开 API / 命令命名空间
└── tests/           # 本地/离线/远程、阶段失败/接续、HOME/工作区隔离
```

## 阶段编排与失败语义

- 支持 `agent`、`docs`、`both`；命令参数 > 指定配置 > 环境变量 > 默认值；旧参数薄适配，冲突须澄清；整体预览零持久化写入。
- 预锁定最小运行集合无额外包身份；启动时无需预装求解器；获取失败不写目标；禁止隐式修改全局环境。
- 阶段分别验收：Agent 失败阻断知识库阶段；知识库失败保留已成功 Agent；重试前核对身份与组合后仅接续未完成阶段；知识库由领域模块初始化并保护用户元库、长期来源与恢复材料。
- 统一 agent 命令命名空间由 Foundation Agent CLI 提供，Distribution 不另发 CLI 包；目标技能按安装、升级、修复、卸载、发行与知识库管理意图分别编排，模块不回调 Skill 私有脚本。

## 依赖与验收

- 依赖 Publishing 的引导资源、Resolution 求解与 Installation 事务公开能力；不依赖领域实现或 Skill/`dev/`。
- 验收：空环境自举、按锁复现、单包升级、离线零联网、HOME 隔离、多平台入口、写入失败回滚后重试、共享资源卸载、同目标仅重试知识库、部分发布失败与显式续跑。

## 公开输入输出

- 输入：组件（agent/docs/both）、安装位置/平台/工作区/文档目标、包选择与预览参数、本地/管道/元库/离线包/授权远程来源、环境变量与配置。
- 输出：root `bootstrap.sh` launcher、预锁定最小运行资源、整体预览（零持久化写入）、Agent/知识库阶段结果与检查点、部分完成报告与恢复入口；Agent 失败阻断知识库，知识库失败保留 Agent 并仅接续未完成阶段。
