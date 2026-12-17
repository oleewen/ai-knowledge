# docs-indexing 工作流

主线与脚本调用 SSOT。门禁见 [gates.md](gates.md)。一个输出组 = 目标 `INDEX-GUIDE.md` + 文内锚点。

## 1. 确定输入

读取目标仓约定、`.docsconfig` 与现有指南；采用用户已明确参数，仅补影响执行的缺口 — [parameters.md](parameters.md)。

区分仓库根、`DOC_DIR` 扫描根与 `output` 位置。根仓库地图须在确认范围内补查源码与配置，不能把文档目录统计冒充全仓覆盖。

先只读检查路径、基线与工作区；incremental 缺有效基线 → [基线选项](parameters.md#2-增量基线)，不自行换模式。参数完整后进入写前意图澄清；预览无需写入授权。

## 2. 收集证据

按 [scan-spec.md](scan-spec.md) 定深度、排除集与增量集合，再读取相应内容。脚本只辅助枚举，不能代替阅读。

```bash
# SKILL_DIR = 本次加载的 docs-indexing 目录；在目标仓库运行
bash "$SKILL_DIR/scripts/indexing.sh" --mode full --depth 2 --dry-run
```

参数以本轮已确认值替换。incremental 须带有效 `--since` 或从目标指南读锚点；只读扫描不自动推进基线。

## 3. 更新指南

获当前单元写入授权后，按 [knowledge-layer-spec.md](knowledge-layer-spec.md) 选择模板，并遵循 [精简原则](../../../modules/core/writing/contracts/simplify.md) 整理正文。新建从 `assets/index-guide-templates/` 起步。

- 增量合并增/改/重命名/删除影响，保留未变章节。
- 原样保留 frontmatter 与 `docs-build:entity-index:begin/end`；实体块失效引用交 docs-build。
- 可选 `--rewrite` 仅更新扫描运行块；运行块或文件数 ≠ 指南完成。
- 按 [quality-checklist.md](quality-checklist.md) 检查。失败先修，不写完成锚点。

## 4. 记录完成并烤干

指南成功后，按 [indexing-log-spec.md](indexing-log-spec.md) 显式更新文内锚点。预览、仅扫描、更新运行块或失败 ≠ 索引完成。

烤干：覆盖面、增量依据、保留块、导航与受众（共享 audience + checklist 差额）。收敛后按 [单元推进协议](../../../modules/core/collaboration/contracts/unit-cycle.md) 给出 `C/M/G/S/F` 并停住。严格 ontology 校验与查询仅在用户需要时进 [docs-ontology](../../docs-ontology/SKILL.md)。
