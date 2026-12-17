#!/usr/bin/env bash
set -euo pipefail

DOCS_UPGRADE_SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DOCS_UPGRADE_AGENT_DIR="$(cd "$DOCS_UPGRADE_SKILL_DIR/../.." && pwd)"
DOCS_UPGRADE_SCRIPT="${DOCS_UPGRADE_TEST_SCRIPT:-$DOCS_UPGRADE_SKILL_DIR/scripts/docs-upgrade.sh}"
# shellcheck source=../../../dev/testing/test-core.sh
source "$DOCS_UPGRADE_AGENT_DIR/dev/testing/test-core.sh"

new_tmp_dir() {
  mktemp -d "${TMPDIR:-/tmp}/docs-upgrade-tests.XXXXXX"
}

pin_workspace_for_repo() {
  local repo="${1:?}" agent_root="${2:?}" agent_dir="${3:-.agents}"
  mkdir -p "${agent_root}/${agent_dir}"
  printf 'WORK_SPACE=%s\n' "$(dirname "$repo")" >"${agent_root}/${agent_dir}/configs"
}

init_meta_main() {
  local repo="${1:?}"
  git -C "$repo" init -q
  git -C "$repo" symbolic-ref HEAD refs/heads/main
  git -C "$repo" config user.name fixture
  git -C "$repo" config user.email fixture@example.invalid
}

commit_meta_release() {
  local repo="${1:?}" version="${2:?}"
  git -C "$repo" add -A
  git -C "$repo" commit -qm "docs-publish: version $version"
}

ensure_meta_release() {
  local repo="${1:?}" version="${2:-2026.12.01}"
  if ! git -C "$repo" rev-parse --git-dir >/dev/null 2>&1; then
    init_meta_main "$repo"
    commit_meta_release "$repo" "$version"
  fi
}

# 依赖调用方定义 run_upgrade；按 dry-run 的分批计划逐批 apply，最后执行 global。
apply_plan_batches() {
  local output="${1:?dry-run output}" batch mode
  local -a batches=() mode_args=()
  if ! grep -q '^== 分批计划 ==' "$output" 2>/dev/null; then
    run_upgrade --dry-run
  fi
  mode="$(sed -n 's/.* mode=\([^ ]*\).*/\1/p' "$output" | head -1)"
  [[ -z "$mode" ]] || mode_args=(--mode "$mode")
  mapfile -t batches < <(
    awk '/^== 分批计划 ==/ { active=1; next }
         active && /^ / { sub(/^ /, ""); print; next }
         active { exit }' "$output"
  )
  for batch in "${batches[@]:-}"; do
    [[ -n "$batch" ]] || continue
    run_upgrade --apply-scaffold "${mode_args[@]}" --batch "$batch"
  done
  run_upgrade --apply-scaffold "${mode_args[@]}" --batch global
}

ensure_test_agent_home() {
  local tmp="${1:?}"
  local home="${tmp}/fake-home"
  mkdir -p "${home}/.agents/scripts"
  printf '%s\n' '#!/usr/bin/env bash' '# test stub' >"${home}/.agents/scripts/docs-core.sh"
  export HOME="$home"
}
