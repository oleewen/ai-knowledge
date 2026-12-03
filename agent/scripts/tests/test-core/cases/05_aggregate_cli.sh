#!/usr/bin/env bash
set -euo pipefail
SCRIPTS="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
source "$SCRIPTS/test-core.sh"

fixture="$(mktemp -d)"
trap 'rm -rf "$fixture"' EXIT
mkdir -p "$fixture/agent/scripts/lib" "$fixture/agent/scripts/tests/lib"
cp "$SCRIPTS/test-core.sh" "$fixture/agent/scripts/"
cp "$SCRIPTS/lib/"{path,bash}.sh "$fixture/agent/scripts/lib/"
cp "$SCRIPTS/tests/lib/"{assertions,runner}.sh "$fixture/agent/scripts/tests/lib/"
cp "$SCRIPTS/tests/run.sh" "$fixture/agent/scripts/tests/run.sh"

aggregate="$fixture/agent/scripts/tests/run.sh"

# 夹具只验证聚合编排：注册表 runner 统一改成 stub shell，避免执行真实 cases/unittest/pytest。
python3 - "$aggregate" "$fixture" <<'PY'
from pathlib import Path
import re
import sys

aggregate = Path(sys.argv[1])
fixture = Path(sys.argv[2])
text = aggregate.read_text(encoding="utf-8")
match = re.search(r"^SUITE_REGISTRY=\((.*?)^\)\s*$", text, re.M | re.S)
if not match:
    raise SystemExit("fixture run.sh missing SUITE_REGISTRY")
entries = []
names = []
for raw in match.group(1).splitlines():
    line = raw.strip().strip("'")
    if not line or line.startswith("#"):
        continue
    name, _runner, mode = line.split("|", 2)
    stub = f"agent/scripts/tests/_stub/{name}/run.sh"
    entries.append(f"  '{name}|{stub}|{mode}'")
    names.append(name)
aggregate.write_text(text[: match.start()] + "SUITE_REGISTRY=(\n" + "\n".join(entries) + "\n)" + text[match.end() :], encoding="utf-8")

def write_stub(path: Path, suite_name: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        f'printf "%s\\n" {suite_name!r} >>"${{SUITE_TRACE:?}}"\n'
        f'[[ "${{FAIL_SUITE:-}}" != {suite_name!r} ]]\n',
        encoding="utf-8",
    )
    path.chmod(0o755)

for name in names:
    write_stub(fixture / "agent/scripts/tests/_stub" / name / "run.sh", name)

# 路径形式 --suite 仍解析 META_ROOT 相对脚本，保留兼容 stub。
write_stub(fixture / "agent/scripts/tests/test-core/run.sh", "test-core")
PY

export SUITE_TRACE="$fixture/trace"
expected_quick=$'bash-guard\nshared-config\nshared-io\nshared-runtime\ntest-core\ndocs-publish\nforbidden-file-refs\nlink-reachable\nknowledge-validation\nfederation-write\ndocs-link\nokf\ndocs-okf\nagent-install\nbootstrap'
"$BASH" "$aggregate" --help >"$fixture/help"
[[ ! -e "$SUITE_TRACE" ]] || fail '帮助调用执行了套件'
assert_contains 'shared-config shared-io shared-runtime test-core' "$fixture/help"
"$BASH" "$aggregate" >"$fixture/output"
[[ "$(cat "$SUITE_TRACE")" == "$expected_quick" ]] || fail '默认 quick 套件集合或顺序改变'
: >"$SUITE_TRACE"
"$BASH" "$aggregate" --full >"$fixture/output"
skill_suites=(docs-agent docs-upgrade docs-indexing sdx-analysis sdx-feature sdx-prd sdx-architect sdx-design sdx-test sdx-solution sdx-domains docs-archive docs-build docs-distill docs-merge docs-revise docs-simplify docs-tag)
expected_full="$expected_quick"$'\ndocs-install\n'"$(printf '%s\n' "${skill_suites[@]}")"
[[ "$(cat "$SUITE_TRACE")" == "$expected_full" ]] || fail 'full 套件集合或顺序改变'

for selection in test-core agent/scripts/tests/test-core/run.sh docs-okf-browser; do
  : >"$SUITE_TRACE"
  "$BASH" "$aggregate" --suite "$selection" >"$fixture/output"
  expected_selection=test-core
  [[ "$selection" != docs-okf-browser ]] || expected_selection=docs-okf-browser
  [[ "$(cat "$SUITE_TRACE")" == "$expected_selection" ]] || fail '单套件短名或路径选择失效'
done
: >"$SUITE_TRACE"
if FAIL_SUITE=test-core "$BASH" "$aggregate" --quick >"$fixture/output"; then
  fail '聚合器吞掉失败套件退出码'
fi
[[ "$(cat "$SUITE_TRACE")" == "$expected_quick" ]] || fail '聚合器遇到失败后未继续'
assert_contains '失败套件数: 1' "$fixture/output"
if "$BASH" "$aggregate" --suite absent >"$fixture/output" 2>&1; then
  fail '聚合器接受了缺失套件'
fi
pass '聚合 quick/full 顺序、帮助、单套件与失败传播保持'
