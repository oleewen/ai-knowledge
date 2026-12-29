#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
DOCS_BOOTSTRAP_SCRIPT="$ROOT_DIR/bootstrap.sh"
source "$ROOT_DIR/agent/dev/testing/test-core.sh"

new_fake_home() {
  local home
  home="$(mktemp -d "${TMPDIR:-/tmp}/docs-bootstrap-tests.XXXXXX")"
  (cd "$home" && pwd -P)
}

# 只在临时 Git 内发布四层模板，管道与显式来源都读取同一份提交。
prepare_source() {
  local repo="$1" layer
  mkdir -p "$repo"
  (cd "$ROOT_DIR" && git ls-files -z agent bootstrap.sh README.md | tar --null -T - -cf -) | tar -xf - -C "$repo"
  git -C "$repo" init -q -b main
  for layer in application business enterprise system; do
    mkdir "$repo/$layer"
    printf 'version: 2026.1228.1\n' >"$repo/$layer/DESIGN.md"
  done
  git -C "$repo" add -f .
  git -C "$repo" -c user.name=test -c user.email=test@example.invalid commit -qm 'docs-publish: version 2026.1228.1' -m 'KB-Cutover: 1'
}

assert_source() {
  local repo="$1" project="$2"
  assert_contains "SOURCE=$repo" "$project/.docsconfig"
  assert_contains "BASELINE_COMMIT=$(git -C "$repo" rev-parse HEAD)" "$project/.docsconfig"
  assert_contains 'BASELINE_VERSION=2026.1228.1' "$project/.docsconfig"
  assert_contains 'version: 2026.1228.1' "$project/docs/DESIGN.md"
  assert_contains 'links: []' "$project/docs/knowledge-links.yaml"
}

# Full 内不能递归启动 Full。仅对临时 HOME 注入隔离回归凭据，仍验证真实预览批准和事务。
prepare_install() {
  local home="$1"
  export AGENT_INSTALL_PYTHON="$home/isolated-python"
  printf '#!/usr/bin/env bash\nexec %q -IB %q "$@"\n' "${TEST_PYTHON:-python3}" \
    "$ROOT_DIR/agent/dev/testing/bootstrap/isolated.py" >"$AGENT_INSTALL_PYTHON"
  chmod +x "$AGENT_INSTALL_PYTHON"
}

run_docs_bootstrap() {
  local fake_home="$1"
  shift
  HOME="$fake_home" \
    GIT_REPO_URL="${BOOTSTRAP_SOURCE:-$ROOT_DIR}" \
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
    "${BASH:-$(command -v bash)}" "$DOCS_BOOTSTRAP_SCRIPT" --meta "${BOOTSTRAP_SOURCE:-$ROOT_DIR}" "$@"
}
