# docs-agent 质量验收

勾选壳；三文件职责见 [three-file-spec.md](three-file-spec.md)。共享受众：[modules/core/writing/contracts/audience.md](../../../modules/core/writing/contracts/audience.md)。

## 本技能受众差额

| 宜写 | 宜弱化 |
| --- | --- |
| 与三文件矩阵一致的职责内容 | 把命令百科 thrice 写入 README/AGENTS/INDEX |
| 短路径、约束、查阅顺序（AGENTS） | 复制 INDEX 的「扩展资源 / 工具链」长表 |
| Quick start、文档表、目录树（README） | Agent 角色长文进 README |

## 结构与受众

- [ ] README 面向人类：一句定位、Quick start、导航、唯一目录树
- [ ] AGENTS 面向 AI：简述职责，以实际 Index 路径引导查阅
- [ ] README 与 AGENTS 不复制大段正文、命令手册或 Index §3 表

## 事实与链接

- [ ] README、AGENTS、Index 链接路径一致且可达
- [ ] 目录树只来自 Index §2；未读章节不写成已核实事实
- [ ] `update` 保留有效正文；不改职责、覆盖策略或稳定链接，除非已确认

## 校验

```bash
bash "$SKILL_DIR/scripts/validate-guide.sh" --root <repo> --output readme
```

`--output` 按当前文件选 readme/agents；两文件均完成后用 both 查重复度。烤干未通过时不报告当前单元已收敛。
