#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)/test-core.sh"

fixture="$(mktemp -d)"
trap 'rm -rf "$fixture"' EXIT
mkdir -p "$fixture/cases/nested"
printf 'exit 0\n' >"$fixture/cases/20_pass.sh"
printf 'exit 7\n' >"$fixture/cases/10_fail.sh"
printf 'exit 9\n' >"$fixture/cases/nested/01_ignored.sh"
printf 'ignored\n' >"$fixture/cases/ignored.txt"
list="$(test_collect_case_scripts "$fixture/cases")"
[[ "$list" == "$fixture/cases/10_fail.sh"$'\n'"$fixture/cases/20_pass.sh" ]] || fail '用例收集顺序或范围改变'
mapfile -t CASES <<<"$list"
if test_run_case_suite '混合套件' "$BASH" "${CASES[@]}" >"$fixture/output"; then
  fail '失败用例未传播到套件退出码'
fi
assert_contains '总计: 2, 通过: 1, 失败: 1' "$fixture/output"
test_run_case_suite '成功套件' '' "$fixture/cases/20_pass.sh" >"$fixture/output"
assert_contains '总计: 1, 通过: 1, 失败: 0' "$fixture/output"

# 并行仍须跑完并汇总；用时间区间重叠判断，避免整机争用把墙钟拉长。
intervals_overlap() {
  python3 - "$1" "$2" "$3" "$4" <<'PY'
import sys
from pathlib import Path
a0 = float(Path(sys.argv[1]).read_text())
a1 = float(Path(sys.argv[2]).read_text())
b0 = float(Path(sys.argv[3]).read_text())
b1 = float(Path(sys.argv[4]).read_text())
raise SystemExit(0 if a0 < b1 and b0 < a1 else 1)
PY
}
cat >"$fixture/cases/30_slow_a.sh" <<EOF
python3 -c 'import time; p="$fixture/a"; open(p+".start","w").write(str(time.time())); time.sleep(0.4); open(p+".end","w").write(str(time.time()))'
EOF
cat >"$fixture/cases/31_slow_b.sh" <<EOF
python3 -c 'import time; p="$fixture/b"; open(p+".start","w").write(str(time.time())); time.sleep(0.4); open(p+".end","w").write(str(time.time()))'
EOF
TEST_JOBS=2 test_run_case_suite '并行套件' "$BASH" \
  "$fixture/cases/30_slow_a.sh" "$fixture/cases/31_slow_b.sh" >"$fixture/parallel"
assert_contains '总计: 2, 通过: 2, 失败: 0' "$fixture/parallel"
intervals_overlap "$fixture/a.start" "$fixture/a.end" "$fixture/b.start" "$fixture/b.end" \
  || fail '用例未并行'
pass '收集保持顶层排序，运行器继续执行并汇总失败'
