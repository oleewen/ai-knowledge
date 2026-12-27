# 原生技能来源与校验

锁记录七个上游原生入口。grilling 的上游记录只用于验证回退来源，仓内新版独立发布。默认测试校验来源锁摘要和许可。提供固定提交的解包目录后，另按 upstream 字段校验每个文件的原始字节。升级时复核差异后同步更新 test_native.py 中的锁摘要。下表仅记录首次导入。

2026-12-26 在 fe015181 上核对 P01。[来源锁](sources.lock.json) 的路径相对
[上游固定提交](https://github.com/mattpocock/skills/tree/0cf239c83ccd814b53e8d526dd7bef0e9a49aca3)。
[MIT 许可和版权声明](LICENSE) 适用于下列七个技能，分发时随附。
每个文件按原始字节记录上游、当时安装副本、首次导入的 SHA-256。
后续定制可以偏离 imported。null 表示文件缺失。

| 技能 | 安装依据 | 首次导入决定 |
| --- | --- | --- |
| to-spec、to-tickets、tdd、code-review | 安装锁的仓库、提交、入口路径一致 | 10 个文件与上游相同 |
| implement-spec | 同上 | 保留本机第 9 步。仅合入后按实施者报告的精确分支名用 `git branch -d` 清理，禁用强删和通配符，完成后复核 |
| grilling | 无锁，来源未核实 | 保留本机正文。调查期间只等待依赖结果的问题。上游另有肯定回答约定、新上下文和事实查全措辞，留待改造时审查 |
| implement | 无锁，来源未核实 | 保留本机正文的一行空行差异。从上游补入缺失的 agents/openai.yaml，核实禁止隐式调用 |

## 复现与升级审查

在仓库根执行，BASE 和 NEW 分别指向解包后的原上游和候选上游根目录。
首次复核可令 NEW 等于 BASE。下载使用 GitHub API 的固定提交归档。

```bash
P=.venv/bin/python
A=agent/skills/sdd/tests/upstream
BASE=$(mktemp -d)
curl -fsSL https://api.github.com/repos/mattpocock/skills/tarball/0cf239c83ccd814b53e8d526dd7bef0e9a49aca3 -o "$BASE/base.tar.gz"
tar -xzf "$BASE/base.tar.gz" -C "$BASE" --strip-components 1
cmp "$BASE/LICENSE" "$A/LICENSE"
SDD_UPSTREAM_ROOT="$BASE" "$P" -B -m unittest discover -s "$A/.." -p test_native.py -k pinned || exit 1
NEW=${NEW:-$BASE}
: "${EXTERNAL_SKILLS:?请指定外部技能父目录}"
for name in grilling to-spec to-tickets implement implement-spec tdd code-review; do
  path=skills/engineering/$name
  if [ "$name" = grilling ]; then path=skills/productivity/grilling; fi
  "$P" -B "$A/compare.py" "$BASE/$path" "$EXTERNAL_SKILLS/$name" "$NEW/$path" || exit 1
done
"$P" -B "$A/test_compare.py"
```

首次复核共 16 个技能文件，只有上述三份 SKILL.md 显示 local。
工具只读 UTF-8 文本目录，分别展示相对原版的两份差异。
upstream 和 local 表示单边修改，identical 表示两边改成相同内容。
同一文件两边改成不同内容即 conflict，退出 1。固定样本以 review 为原规则，
分别演练上游改 publish、本仓改 approve 和双方同时改，退出码依次为 0、0、1。
退出 0 也不授权覆盖。逐项审查语义和许可，手工选取改动并回归后再更新接受的提交。
