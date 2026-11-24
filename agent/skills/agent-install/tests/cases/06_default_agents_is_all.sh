#!/usr/bin/env bash
set -euo pipefail

TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../test-lib.sh
source "$TEST_DIR/../test-lib.sh"

FAKE_HOME="$(new_fake_home)"
OUT_FILE="$FAKE_HOME/out.txt"
STORE="$FAKE_HOME/.agents"

cleanup() {
  rm -rf "$FAKE_HOME"
}
trap cleanup EXIT

# 不传 --agents → 默认 cursor,codex,claude
run_agent_install "$FAKE_HOME" --scope=a --dry-run >"$OUT_FILE" 2>&1 \
  || fail "默认 agents=cursor,codex,claude 应成功。输出:\n$(cat "$OUT_FILE")"

for d in cursor codex claude; do
  assert_contains "链接 ${d}：" "$OUT_FILE"
done
for d in trae kiro; do
  if grep -q "链接 ${d}：" "$OUT_FILE"; then
    fail "默认不应链接 ${d}。输出:\n$(cat "$OUT_FILE")"
  fi
done

pass "默认 --agents=cursor,codex,claude 仅链接三 IDE"
