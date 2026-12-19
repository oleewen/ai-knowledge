# artifacts · 会话材料隔离（目标态）

[发布清单](manifest.yaml) · [包接口](contract.md)

> **定位**：维护会话材料存放、引用隔离与公开校验器；按需使用 Foundation `common/filesystem`。
> **边界**：只管理协作材料路径与隔离；不解析知识本体或实体，不替代 Handoff/领域文档。

## 文件级目标目录树

```text
agent/modules/core/collaboration/session/artifacts/
├── README.md        # 包边界、目录树与验收
├── manifest.yaml    # 身份/版本/公开导出（目标态）
├── contracts/       # 会话材料路径、命名与引用隔离规则
├── schemas/         # 材料清单/引用记录结构（目标态）
├── src/             # 路径校验、引用隔离公开校验器
├── interfaces/      # 公开入口与隔离校验接口
└── tests/           # 泄漏检测、路径边界与符号链接
```

## 公开输入输出与依赖

- 输入：会话材料路径、工作区根、待校验文本或清单。
- 输出：隔离校验结果（允许/违规路径与定位）、材料定位；只读校验不自动改写。
- 依赖：可选 `foundation/common/filesystem`；仅当实际使用该能力时声明运行依赖；纯协议模式无需 Foundation。

## 独立升级验收

- 会话目录外不得出现具体文件引用（目录说明与占位模式除外）；校验器可独立只读运行。
- 引用隔离规则可被其他包/Skill 复用；未落地目录以文本标注，不伪造链接。
