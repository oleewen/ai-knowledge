# sdx-solution 排障

症状 → 处置。误用见 [anti-patterns.md](anti-patterns.md)；门禁见 [gates.md](gates.md)。

| 症状 | 检查与处置 |
| --- | --- |
| 元仓或非 solution 层仍想写 SOLUTION | 硬停；在真实 solution 工程或隔离 fixture 验证，不改配置伪装 |
| `bash` 版本不足 | 改用 Bash 5+；macOS 系统 Bash 可能是 3.2 |
| 续写找错草稿 | 不能只凭 `status: draft`；须用户明确当前草稿身份 — [core-concepts](core-concepts.md#多份与现行) |
| 新建时前驱已有后继 | 停；同一前驱最多一个后继 |
| 旧六段校验仅警告 | 警告 ≠ 已迁移；须映射确认后再升级 — [workflow](workflow.md#旧稿映射与版本承接) |
| 校验 0 仍有待核实 | 脚本不判实体关系/授权；按 [质量清单](quality-checklist.md) 收口 |
| `--file` 相对路径不对 | 相对调用时 cwd；版本链仍扫整个 `solutions/` |

参数与退出语义见 [workflow.md](workflow.md#校验与交付)。
