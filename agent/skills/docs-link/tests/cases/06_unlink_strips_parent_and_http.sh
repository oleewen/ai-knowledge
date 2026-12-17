#!/usr/bin/env bash
# unlink：含跨层 HTTP 无 --downgrade-http 则拒绝；无 HTTP 时删除 type:parent
set -euo pipefail

TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../test-lib.sh
source "$TEST_DIR/../test-lib.sh"

if [[ "${BASH_VERSINFO[0]:-0}" -lt 5 ]]; then
  pass "跳过（需 Bash 5+）"
  exit 0
fi

TMP_DIR="$(new_tmp_dir)"
ROOT_DIR="$(cd "$TEST_DIR/../../../../.." && pwd)"
DOCS_LINK="$ROOT_DIR/agent/skills/docs-link/scripts/docs-link.sh"
FAKEHOME="$TMP_DIR/fakehome"
COMPANY="$FAKEHOME/ws/company-repo"
SOLUTION="$FAKEHOME/ws/sln-foo"
STUB="$SOLUTION/docs/knowledge/business/BD-EXAMPLE.md"
HREF='https://github.com/example/company-ea/blob/main/docs/knowledge/business/BD-EXAMPLE/BD-EXAMPLE.md'

cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

mkdir -p "$COMPANY/docs" "$SOLUTION/docs"
git -C "$COMPANY" init -q
git -C "$SOLUTION" init -q
git -C "$COMPANY" remote add origin "https://github.com/example/company-ea.git"
git -C "$SOLUTION" remote add origin "https://example.com/org/sln-foo.git"

cp -R "$ROOT_DIR/company/solution-slots" "$COMPANY/docs/solution-slots"
printf '%s\n' 'links: []' >"$SOLUTION/docs/knowledge-links.yaml"

cat >"$COMPANY/.docsconfig" <<EOF
REPO_DIR=$(basename "$COMPANY")
DOC_DIR=docs
KNOWLEDGE_TYPE=company
AGENT_ROOT=$TMP_DIR
AGENT_DIR=agent
EOF
pin_workspace_for_repo "$COMPANY" "$TMP_DIR" agent

cat >"$SOLUTION/.docsconfig" <<EOF
REPO_DIR=$(basename "$SOLUTION")
DOC_DIR=docs
KNOWLEDGE_TYPE=solution
AGENT_ROOT=$TMP_DIR
AGENT_DIR=agent
EOF
pin_workspace_for_repo "$SOLUTION" "$TMP_DIR" agent

run_link() {
  ( cd "$COMPANY" && HOME="$FAKEHOME" "${BASH:-bash}" "$DOCS_LINK" --link --target "$SOLUTION" )
}

run_unlink() {
  ( cd "$COMPANY" && HOME="$FAKEHOME" "${BASH:-bash}" "$DOCS_LINK" --unlink --target "$SOLUTION" )
}

run_link || fail "docs-link --link 应成功"
grep -Fq 'type: parent' "$SOLUTION/docs/knowledge-links.yaml" \
  || fail "link 后目标应含 type: parent"
assert_file_exists "$COMPANY/docs/knowledge-links.yaml"
grep -Fq 'name: "sln-foo"' "$COMPANY/docs/knowledge-links.yaml" \
  || fail "link 后清单应含 sln-foo"

mkdir -p "$(dirname "$STUB")"
cat >"$STUB" <<EOF
## 依据与证据

- 上游：[BD-EXAMPLE]($HREF)
- 其它：保留
EOF

# 无 --downgrade-http：含跨层 HTTP 时须拒绝，零写入
if run_unlink >"$TMP_DIR/unlink.out" 2>&1; then
  fail "含 HTTP 引用时无 --downgrade-http 的 unlink 应失败"
fi
grep -Fq -- '--downgrade-http' "$TMP_DIR/unlink.out" \
  || fail "应提示须显式 --downgrade-http"
grep -Fq 'type: parent' "$SOLUTION/docs/knowledge-links.yaml" \
  || fail "拒绝后目标 type:parent 应保留"
grep -Fq 'name: "sln-foo"' "$COMPANY/docs/knowledge-links.yaml" \
  || fail "拒绝后源清单应仍含 sln-foo"
grep -Fq "$HREF" "$STUB" || fail "拒绝后正文 HTTP 应原样保留"

# 无正文 HTTP 时方可注销
rm -f "$STUB"
run_unlink || fail "无 HTTP 引用时 unlink 应成功"
grep -Fq 'type: parent' "$SOLUTION/docs/knowledge-links.yaml" \
  && fail "unlink 后目标不应再含 type: parent"
grep -Fq 'name: "sln-foo"' "$COMPANY/docs/knowledge-links.yaml" \
  && fail "unlink 后源清单不应再含 sln-foo"

pass "unlink：无授权拒 HTTP 降级；无 HTTP 时删除 type:parent"
