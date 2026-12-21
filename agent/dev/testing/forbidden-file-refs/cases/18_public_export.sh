#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
new_scan_fixture
mkdir "$SCAN_TMP/input"
compare_scan() {
  local expected="$1" entry status
  for entry in "$TOOLS_SRC/forbidden_file_refs.py" "$FOUNDATION_LIB/forbidden_file_refs.py" \
    "$SCAN_REPO/agent/scripts/"{lib,tools}/forbidden_file_refs.py; do
    status=0
    python3 "$entry" "$SCAN_TMP/input" > "$SCAN_TMP/out" 2> "$SCAN_TMP/err" || status=$?
    [[ "$status" == "$expected" ]] || fail "$entry returned $status"
    if [[ "$entry" == "$TOOLS_SRC/forbidden_file_refs.py" ]]; then
      cp "$SCAN_TMP/out" "$SCAN_TMP/reference.out"
      cp "$SCAN_TMP/err" "$SCAN_TMP/reference.err"
    else
      cmp "$SCAN_TMP/reference.out" "$SCAN_TMP/out"
      cmp "$SCAN_TMP/reference.err" "$SCAN_TMP/err"
    fi
  done
}
compare_scan 0
named_spec_path > "$SCAN_TMP/input/readme.md"
compare_scan 1
pass '源码和安装树扫描结果一致'

installed="$SCAN_REPO/agent/scripts"
mv "$installed/lib/forbidden_file_refs.py" "$SCAN_TMP/saved.py"
run_scan_fixture
[[ "$SCAN_STATUS" == 2 ]] || fail '缺导出应退出 2'
assert_contains 'missing required export' "$SCAN_TMP/stderr"
assert_contains 'forbidden_file_refs.py' "$SCAN_TMP/stderr"
pass '缺必需导出明确失败'

cat > "$installed/lib/forbidden_file_refs.py" <<'PY'
import sys
print(sys.argv[1:])
print("probe", file=sys.stderr)
sys.exit(37)
PY
status=0
python3 "$installed/tools/forbidden_file_refs.py" "a b" --flag \
  > "$SCAN_TMP/out" 2> "$SCAN_TMP/err" || status=$?
[[ "$status" == 37 && "$(cat "$SCAN_TMP/out")" == "['a b', '--flag']" &&
   "$(cat "$SCAN_TMP/err")" == probe ]] || fail '旧入口必须透明转发'
pass '替换公开入口后旧命令仅转发'

mv "$installed/tools/forbidden_file_refs.py" "$SCAN_TMP/legacy.py"
run_scan_fixture
[[ "$SCAN_STATUS" == 37 ]] || fail '默认直接调用公开导出'
mv "$SCAN_TMP/legacy.py" "$installed/tools/forbidden_file_refs.py"
AGENT_LEGACY_TOOL_ENTRY=1 run_scan_fixture
[[ "$SCAN_STATUS" == 37 ]] || fail '兼容开关应可恢复旧命令'
pass '默认入口与兼容回退均可用'
