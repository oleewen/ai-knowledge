# 固定审查范围

1. 用 `git rev-parse --verify "$start^{commit}"` 和 `git rev-parse --verify "$candidate^{commit}"` 固定提交 B、C。当前分支候选默认 HEAD。明确要求共同祖先时先以 `git merge-base "$B" "$C"` 解析起点。
2. 用 `git log --oneline "$B..$C"` 列提交，`git diff "$B" "$C"` 看净变化，必要时逐个 git show。候选对应工作树另查 `git diff --cached "$C"`、`git diff` 和 `git ls-files --others --exclude-standard`，读取相关未跟踪内容。区分已提交、暂存、未暂存及无关修改。
3. 将相同版本、差异和只读边界交给两个独立上下文并行审查，互不传递结论。无子代理时分两轮独立记录并披露限制。
   - 工程规范（Standards）。核对适用的 AGENTS.md、CONTRIBUTING.md、CODING_STANDARDS.md 和项目契约。逐项引用规则与违规位置。重复逻辑、命名含混等只作建议，项目明文约定优先。
   - 行为符合度（Spec）。逐条对照批准依据、接口与盲区，检查遗漏、越界、错误行为和回归证据。保留失败输入，区分已复现缺陷和未验证风险。
4. 分栏报告各自的问题数和最高影响。每项给出文件行号、依据、预期与实际、影响、阻断范围和复验方式。标明版本、命令、样本及未覆盖范围，区分测试、工程检查、回放、走查和人工确认。无发现也写明范围，两个方向不合并排名。
