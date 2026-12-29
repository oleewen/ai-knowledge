#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"
FAKE_HOME="$(new_fake_home)"
trap 'rm -rf "$FAKE_HOME"' EXIT
mkdir -p "$FAKE_HOME/.agents/.agent-install" "$FAKE_HOME/workspace"
# Minimal ownership record whose artifact digest cannot match any real package tree.
printf '%s\n' \
  '{"version":1,"packages":[{"name":"core/foundation","kind":"module","version":"2026.12.01.1","source":"modules/core/foundation","target":"modules/core/foundation","manifest_digest":"'"$(printf '0%.0s' {1..64})"'","artifact_digest":"'"$(printf '0%.0s' {1..64})"'"}]}' \
  > "$FAKE_HOME/.agents/.agent-install/ownership.json"
mkdir -p "$FAKE_HOME/.agents/modules/core/foundation"
printf 'tampered\n' > "$FAKE_HOME/.agents/modules/core/foundation/README.md"
before="$(find "$FAKE_HOME/.agents" -type f -print0 | sort -z | xargs -0 shasum -a 256 | shasum -a 256)"
if HOME="$FAKE_HOME" GIT_REPO_URL='/not-a-repository' GIT_REF='HEAD' \
  "${BASH:-$(command -v bash)}" "$DOCS_BOOTSTRAP_SCRIPT" \
  --meta "$ROOT_DIR" --components=agent --agents=codex --agent-scope=home --packages=agent-install \
  >"$FAKE_HOME/out" 2>&1; then
  fail "归属摘要不一致时 bootstrap 应阻断"
fi
assert_contains '旧记录须先迁移' "$FAKE_HOME/out"
after="$(find "$FAKE_HOME/.agents" -type f -print0 | sort -z | xargs -0 shasum -a 256 | shasum -a 256)"
[[ "$before" == "$after" ]] || fail "阻断时不得改动既有安装"
pass "既有归属摘要不一致时在写入前阻断"
