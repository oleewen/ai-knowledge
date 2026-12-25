#!/usr/bin/env bash
# 本地提交门禁：静态检查、受影响套件和必要的 integration。
if (( ${BASH_VERSINFO[0]:-0} < 5 )); then
  _self_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  _bash5="$(bash "$_self_dir/env.sh" --bash)" || {
    printf '[FATAL] 需要 Bash 5+\n' >&2
    exit 1
  }
  exec "$_bash5" "$0" "$@"
fi
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
STATIC_ONLY=0
case "${1:-}" in
  --static-only) STATIC_ONLY=1 ;;
  --help|-h)
    cat <<'HELP'
用法: bash agent/dev/testing/local-gate.sh [--static-only]

默认执行静态检查、受影响常规套件；若变更涉及架构、集成、安装入口或配置，
再执行完整 integration 套件。--static-only 只执行静态检查。
HELP
    exit 0
    ;;
  '') ;;
  *) printf '未知参数: %s\n' "$1" >&2; exit 2 ;;
esac

printf '== 本地门禁：静态检查 ==\n'
bash "$ROOT/agent/dev/testing/static-check.sh"
[[ "$STATIC_ONLY" == 1 ]] && exit 0

printf '== 本地门禁：受影响常规套件 ==\n'
RESULTS_DIR="$(mktemp -d "${TMPDIR:-/tmp}/local-gate.XXXXXX")"
trap 'rm -rf "$RESULTS_DIR"' EXIT
bash "$ROOT/agent/dev/testing/run.sh" --affected --no-integration --results-dir "$RESULTS_DIR/affected"

CHANGED="$(git -C "$ROOT" diff --cached --name-only --diff-filter=ACMR 2>/dev/null || true)"
if [[ -z "$CHANGED" ]]; then
  CHANGED="$(git -C "$ROOT" diff --name-only --diff-filter=ACMR HEAD -- 2>/dev/null || true)"
fi
if printf '%s\n' "$CHANGED" | grep -Eq '(^|/)(agent/dev/integration/|agent/modules/sdx/|agent/skills/|bootstrap\.sh$|manifest\.yaml$|\.docsconfig$|agent/dev/testing/run\.sh$)'; then
  printf '== 本地门禁：完整 integration ==\n'
  bash "$ROOT/agent/dev/testing/run.sh" --suite integration --results-dir "$RESULTS_DIR/integration"
fi
printf '[OK] 本地门禁通过\n'
