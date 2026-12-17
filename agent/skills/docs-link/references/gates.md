# docs-link 推进协议（binding）

轻流程：[C/M/S/F](../../../modules/core/collaboration/contracts/light-flow.md)；无 G、不绑定写前意图澄清。误用见 [anti-patterns.md](anti-patterns.md)。

## 执行前

- 收口源 cwd、动作、target（及名称/实体 ID）；已明确不重问
- cwd 须为 company / solution / system 合法 Git 根；非法则停，不代 `cd`
- check：只读可直接跑；其余动作先同参 `--dry-run` 展示实际影响
- `--resume` / `--operation-check` 已停用；出现则停并改走修订计划

## 必须停下

| 情况 | 处理 |
| --- | --- |
| 真写前无覆盖源仓×target×动作×名称的授权 | 停；泛称「建联一下」≠ 确认未知变更 |
| `--rewrite-http` 无明示改正文意图 | 停；普通建联授权不含正文改写 |
| 整体注销缺有效依赖处置 / HTTP 降级计划 | 停或只完成已授权局部；未闭环不得称整体完成 |
| 全量 check 后要求批量 repair | 拒绝；写入单元一次一个 target |
| 参数变、预览不符、冲突、权限不足 | 停；给结论、推荐与数字选项；不扩大目录或删数据 |
| 联邦锁冲突 / 清单指纹变化 | 停；见 [并发与部分失败](../../../modules/knowledge/federation/contracts/federation.md#并发与部分失败) |
| 要求按操作 ID 续办或查 DOC_DIR 操作 YAML | 停；不写操作记录，无 ID 可续办 |

## 写后

按 [统一校验](../../../modules/platform/validation/contracts/quality.md) 分项报告登记/槽位、引用与跨库；未处理项标未完成。受众 A/B 见 [modules/core/writing/contracts/audience.md](../../../modules/core/writing/contracts/audience.md)。等轻流程动作；`F` = 按序补齐已确认范围，不跳过逐项预览。

## 确认摘要

```text
源仓 / 层级：<路径 / company|solution|system|application>
动作 / target / 名称：<归属|消费 / 目标路径或 URL / 名称或实体ID>
预计变化：<check 无；repair 单槽位；link/unlink 清单+槽位+依赖影响>
正文改写：<无需；或已明示前缀替换/HTTP降级范围>
目标状态：<可达已核实；或仅源侧，跨库待核实>
执行保障：<本机锁、清单指纹；不写操作记录；缺项则停>
授权：<仅预览 / 已确认当前计划 / 待确认>
C 确认 / M 修改 / S 跳过 / F 补齐已确认范围
```
