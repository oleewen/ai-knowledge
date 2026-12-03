#!/usr/bin/env bash
# HTTP 改写只在显式 link 时发生；预览不能产生正文变化或 Python 缓存。
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
# 旧父不可达或引用目标未核实须非零退出；不落操作记录、无 ID 可续办。
scenario() (
fixture_pair
cat > "$TMP_DIR/old-parent" <<'EOF'
links:
  - type: parent
    repository: "https://github.com/example/old.git"
    path: "${WORK_SPACE}/old"
    dir: "docs"
    name: "old"
    label: "old"
EOF
cp "$TMP_DIR/old-parent" "$TGT/docs/knowledge-links.yaml"
mkdir -p "$TGT/docs/knowledge/business"
old='https://github.com/example/old/blob/main/docs/knowledge/business/BD-X.md'
new='https://github.com/example/source/blob/main/docs/knowledge/business/BD-X.md'
printf '[BD-X](%s)\n' "$old" > "$TGT/docs/knowledge/business/BD-X.md"
snapshot_pair > "$TMP_DIR/before"
run_link --link --target "$TGT" "$@" --dry-run > "$TMP_DIR/out" 2>&1
snapshot_pair > "$TMP_DIR/after"
cmp "$TMP_DIR/before" "$TMP_DIR/after"
if run_link --link --target "$TGT" "$@" > "$TMP_DIR/out" 2>&1; then
  fail '引用目标和旧父未核实不能宣称完成'
fi
assert_contains '未闭环' "$TMP_DIR/out"
[[ ! -e "$SRC/docs/governance/operations" ]] || fail '未闭环不应落 DOC_DIR 操作记录'
if (($#)); then
  assert_contains "$new" "$TGT/docs/knowledge/business/BD-X.md"
  assert_not_contains "$old" "$TGT/docs/knowledge/business/BD-X.md"
else
  assert_contains "$old" "$TGT/docs/knowledge/business/BD-X.md"
fi
)
scenario
scenario --rewrite-http
pass 'HTTP 默认不改，显式预览只读；改写后未知引用仍待复核'
