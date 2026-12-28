# agent-upgrade 参数

| 参数 | 含义 |
| --- | --- |
| `--source-kind repo\|third-party` | 一次只处理一个来源 |
| `--source` / `--store` | 来源标识与已有环境目录。官方环境传 HOME，第三方传已核实的 CLI 工作目录 |
| `--packages` | 逗号分隔的已装根。同名时官方根用 `module:a` 或 `skill:a` |
| `--lock` | 官方精确锁。可省略来源和包名，从已装环境和锁推导。附加选择必须与锁一致 |
| `--approve` | 当前来源预览返回的 approval |
| `--joint` | 官方 apply 时逐项确认预览 joint 中的根，以逗号分隔 |
| `--cli` / `--evidence` | 第三方已核实的可执行文件与只读盘点 JSON，预览和执行都必填 |

## 正式源

入口 `main(argv, official=...)` 每次调用 `official(source)` 重新取得已验证的稳定发行上下文、v2 包候选和 CLI 候选。上下文含 source、snapshot、platform。提供者须核对官方索引、身份、版本及清单和制品摘要。包采用相对包根的 ZIP，技能声明取自包内 SKILL.md。未接入提供者时停止，禁止从源码目录补包。

## 第三方证据

只使用独立核实的本机盘点结果。先查受管记录、生态候选、工具能力和实际命令，拒绝来源自行提供的执行参数。预览不启动 CLI。

- `source`、`store` 必须匹配来源与规范化绝对目录，`operation` 固定为 `upgrade`。
- `cli_sha256` 绑定已审核工具，`argv` 为该工具精确选择来源和候选的参数数组，不含程序名。仅支持已独立核实采用以下语法的工具。入口在预览和执行时按包名升序构造 `upgrade --source <来源> <包名>@<候选版本> ...`，逐项比对 `argv`，仅执行入口构造的参数。缺项、改序或附加选项均拒绝。
  - 示例为 `["upgrade", "--source", "ecosystem", "demo@2"]`。来源和包名以 ASCII 字母或数字开头，后续可用 ASCII 字母、数字或 `._-`，来源还可用 `:/`。候选版本为一段或多段以点分隔的数字字符串。
- `packages` 以包名为键，每项含已装版本 `installed`、候选版本 `candidate`、受管基线 `baseline` 与候选文件 `expected`。后两项均以相对路径映射到文件 SHA256，包含应核验的本地记录。禁止夹带凭据。
