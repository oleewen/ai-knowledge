# todo · 待办生命周期（目标态）

[发布清单](manifest.yaml) · [包接口](contract.md)

> **定位**：管理开放待办生命周期：登记、更新、挂起与勾销；Skill 将流程输出的未闭合事项交给本包。纯协议包，无需 Foundation 运行时。
> **边界**：只记可执行未勾销待办；不记录决策日志或运行史。现行协议见 [contracts/todo.md](../../contracts/todo.md)。

## 文件级目标目录树

```text
agent/modules/core/collaboration/session/todo/
├── README.md        # 包边界、目录树与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── contracts/       # 待办条目、依赖、勾销与空壳规则
├── schemas/         # 待办条目结构（YAML/JSON Schema）
├── src/             # 登记、更新、勾销与幂等判定
└── tests/           # 生命周期、依赖、幂等与勾销证据
```

## 公开输入输出与依赖

- 输入：流程输出的未闭合事项、依赖、证据/完成状态。
- 输出：待办记录、状态、勾销结果；不解析知识交接字段（Handoff 适配开放任务）。
- 依赖：无运行依赖；不依赖 Foundation 运行时。

## 独立升级验收

- 待办只记可执行未闭合动作；重复登记/勾销幂等；勾销需满足确认或验收证据，不静默删除。
- 可点击链接只指向现存 `contracts/todo.md`。
