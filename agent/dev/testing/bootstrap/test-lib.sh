#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
DOCS_BOOTSTRAP_SCRIPT="$ROOT_DIR/bootstrap.sh"
source "$ROOT_DIR/agent/dev/testing/test-core.sh"

new_fake_home() {
  mktemp -d "${TMPDIR:-/tmp}/docs-bootstrap-tests.XXXXXX"
}

run_docs_bootstrap() {
  local fake_home="$1"
  shift
  HOME="$fake_home" \
    GIT_REPO_URL="$ROOT_DIR" \
    GIT_REF='HEAD' \
    "${BASH:-$(command -v bash)}" "$DOCS_BOOTSTRAP_SCRIPT" "$@"
}

# 不验收 clone 的用例复用当前仓，避免重复本地同步。
run_docs_bootstrap_meta() {
  local fake_home="$1"
  shift
  HOME="$fake_home" \
    GIT_REPO_URL='/not-a-repository' \
    GIT_REF='HEAD' \
    "${BASH:-$(command -v bash)}" "$DOCS_BOOTSTRAP_SCRIPT" --meta "$ROOT_DIR" "$@"
}
