# 依赖与架构图规则

> **结论**：`audit_graph(root)` 按本文件判定 ARCH-01 至 ARCH-10。夹具树不必是完整仓库。  
> **范围**：模块与技能的清单依赖、路径引用和分发声明。不规定版本号比较。

**最后更新**: 2026-12-15

本文是架构审计契约。独立入口为 `dev/architecture/run.sh`，旧 `dev/tooling/architecture.py` 仅保留标准规则兼容接口。正反夹具位于 `dev/integration/test_architecture.py`。路径均相对 `agent/`，审计时相对传入的 `root`。

## 发现约定

包是含 `manifest.yaml` 的目录。`kind` 只取 `module` 或 `skill`。模块 `name` 是相对 `modules/` 的路径，例如 `core/foundation`。技能 `name` 是命令名，例如 `kn-build`。同一 `kind` 加 `name` 只能出现一次。

清单字段：

| 字段 | 用途 |
| --- | --- |
| `dependencies` | 包名到版本约束的映射。约束文本不参与本审计 |
| `exports` | 公开名到包内相对文件的映射。比对时只认值，不认键 |
| `distribution.include` | 打进运行包的路径 |
| `distribution.dev` | 已声明的研发资源。声明后可以出现在 `include` |
| `derived` | 派生产物。每项含 `artifact`、`source`、`fingerprint` |

`fingerprint` 是 `source` 文件原始字节的 SHA-256，六十四位小写十六进制。

包内除 `manifest.yaml` 以外的 UTF-8 文本文件用路径引用表达导入。引用是独立出现的 `modules/`、`skills/`、`dev/` 或 `scripts/` 路径。路径标记可以含扩展名里的 `.`，但结尾的 `.` 不属于路径。父目录名为 `contracts` 的 `*.md` 整文件跳过，不把其中的示例当成导入。因此日后为 `modules/core/development` 补上清单时，本文里的 `dev/`、`skills/`、`scripts/` 示例不会自动产生导入类发现。点分 Python 导入不是夹具约定。包不嵌套。

`root/legacy-paths.txt` 每行一条旧路径。空行和 `#` 开头的行忽略。该文件由夹具或迁移清单提供，仓库里可以没有。

`audit_graph(root)` 返回 `list[dict]`。每条只有 `rule`、`source`、`target` 三个字段，路径用 `/`。按规则号、source、target 排序。不写文件，不按基线删减结果。迁移期把历次结果做差；P9 要求对真实 `agent/` 的结果为空。当前没有清单时结果为空，这就是增量起点。

技能可以依赖模块。下面的划分保证同一种夹具违规只落入一条规则。

## ARCH-01 模块反向依赖技能

模块的 `dependencies` 指向某个技能，或模块文件引用 `skills/` 路径。

| 角色 | 路径 |
| --- | --- |
| source | 模块 `manifest.yaml`，或写有引用的文件 |
| target | 技能 `manifest.yaml`，或被引用的 `skills/` 路径 |

清单反例：`core/foundation` 依赖 `kn-build`。正例：模块只依赖另一个模块。

## ARCH-02 跨技能私有导入

技能文件引用另一个技能包内的路径，且该相对路径不是对方 `exports` 的值。技能引用模块不归本规则。

| 角色 | 路径 |
| --- | --- |
| source | 引用所在文件 |
| target | 被引用的 `skills/<name>/...` 路径 |

正例：`skills/alpha` 引用 `skills/beta/src/public.py`，且 beta 导出该文件。反例：同一位置引用未导出的 `src/private.py`。

## ARCH-03 运行依赖 dev

模块或技能文件引用 `dev/` 路径。`dev/` 自身不是包，不扫描其中的文件。

| 角色 | 路径 |
| --- | --- |
| source | 引用所在文件 |
| target | 被引用的 `dev/` 路径 |

正例：技能只引用模块已导出文件。反例：技能引用 `dev/tooling/architecture.py`。

## ARCH-04 依赖环

只看清单 `dependencies` 构成的有向图。节点是包身份：`kind`、`name` 和清单路径。依赖名只连到同 `kind`、同 `name` 的其他清单。模块 `shared` 与技能 `shared` 不是同一节点，技能不因同名模块成环而出现在边上。落在环上的每条边报一次。不存在的包名不参与成环。

| 角色 | 路径 |
| --- | --- |
| source | 依赖方 `manifest.yaml` |
| target | 被依赖方 `manifest.yaml` |

正例：`core/a` 依赖 `core/b`，`core/b` 无依赖。反例：二者互依，两条边都报 `ARCH-04`。

## ARCH-05 未导出接口

一个包的文件引用另一个包内部文件，且该相对路径不是对方 `exports` 的值。自引用不报。技能引用另一个技能的未导出路径只报 ARCH-02。模块引用技能只报 ARCH-01。

因此本规则覆盖模块引用模块、技能引用模块。

| 角色 | 路径 |
| --- | --- |
| source | 引用所在文件 |
| target | 被引用的完整路径 |

正例：`core/app` 引用 `core/lib` 已导出的 `src/api.py`，并声明依赖。反例：引用未导出的 `src/hidden.py`。

## ARCH-06 清单缺依赖

文件引用了另一个包，但本包 `dependencies` 没有对方的 `name`。只引用对方已导出路径时，本规则单独成立。未导出路径同时由 ARCH-02 或 ARCH-05 处理；夹具若要单独验收本规则，应引用已导出路径。模块文件引用技能只报 ARCH-01，不报本规则。

| 角色 | 路径 |
| --- | --- |
| source | 引用所在文件 |
| target | 被使用包的 `manifest.yaml` |

正例：引用已导出文件且清单写了依赖。反例：引用 `core/lib` 的导出文件，但 `core/app` 未声明 `core/lib`。

## ARCH-07 有效旧路径

`legacy-paths.txt` 中的路径仍存在于 `root` 下，且某个包文件引用了它。路径已删除时，引用不是有效旧路径，不报。

| 角色 | 路径 |
| --- | --- |
| source | 引用所在文件 |
| target | 仍存在的旧路径 |

正例：清单写 `scripts/old.py`，磁盘上没有该文件。反例：该文件仍在，且模块引用它。

## ARCH-08 派生漂移

`derived` 项的 `fingerprint` 必须等于 `source` 文件当前字节的 SHA-256。源文件缺失或摘要不一致都算漂移。`fingerprint` 省略或为空时，源文件缺失仍然算漂移。不比较派生产物正文。

| 角色 | 路径 |
| --- | --- |
| source | `artifact` 相对包根后的完整路径 |
| target | `source` 相对包根后的完整路径 |

正例：摘要与 `contracts/in.txt` 字节一致。反例：摘要为 64 个 `0`。

## ARCH-09 未声明研发资源

`distribution.include` 中的项，其首段是 `tests`、`evals` 或 `dev` 时视为研发资源。它必须被 `distribution.dev` 里的某条路径覆盖：两者去掉末尾 `/` 后相等，或 include 落在该前缀之下。`src/` 不是研发资源。

| 角色 | 路径 |
| --- | --- |
| source | 包的 `manifest.yaml` |
| target | 未声明的 include 项原文 |

正例：`include` 含 `tests/`，`dev` 也含 `tests/`。反例：`include` 含 `tests/`，`dev` 为空。

## ARCH-10 重复身份

两个或多个清单的 `kind` 与 `name` 都相同。以路径排序后的第一份为 source，其余每一份各报一条，target 为该清单路径。

正例：模块 `core/foundation` 与技能 `kn-build` 身份不同。反例：两份清单都是模块 `core/foundation`。
