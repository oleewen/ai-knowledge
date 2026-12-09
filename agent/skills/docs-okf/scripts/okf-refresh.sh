#!/usr/bin/env bash
set -euo pipefail

# OKF refresh 编排：frontmatter → 本地校验。
# 实体分表 INDEX-GUIDE.md 实体导航由 /docs-build 写入，本脚本不写。
# 用法: bash {DOC_DIR}/{AGENT_DIR}/skills/docs-okf/scripts/okf-refresh.sh [--knowledge PATH] [--consumer-root PATH ...] [--dry-run]

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RESOLVE="${SCRIPT_DIR}/resolve-okf-paths.sh"
KNOWLEDGE_DIR=""
DRY_RUN=0
CONSUMER_ARGS=()

usage() {
  cat <<EOF
用法: bash {DOC_DIR}/{AGENT_DIR}/skills/docs-okf/scripts/okf-refresh.sh [--knowledge PATH] [--consumer-root PATH ...] [--dry-run]

按序执行 OKF refresh（可重复运行）：
  1. inject_frontmatter
  2. validate-okf（本地校验）

视角导航块 {DOC_DIR}/INDEX-GUIDE.md 实体导航 → /docs-build（generate_knowledge_index.py）。

须有效 .docsconfig（含 KNOWLEDGE_TYPE、AGENT_DIR）。knowledge 默认为 {DOC_DIR}/knowledge；--knowledge 可覆盖为仓库相对完整路径。
脚本路径取自 {DOC_DIR}/{AGENT_DIR}/skills/docs-okf/scripts（不依赖 repo_abs/agent/）。

--consumer-root 可重复：追加消费声明扫描根，并递归已登记 child；parent/dependency 仅供目标定位。输出报告实际覆盖范围。
EOF
}

# shellcheck disable=SC1091
source "$RESOLVE"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --consumer-root)
      [[ $# -ge 2 && -n "$2" && "$2" != --* ]] || { echo '缺少 --consumer-root' >&2; exit 1; }
      CONSUMER_ARGS+=(--consumer-root "$2"); shift 2 ;;
    --consumer-root=*)
      [[ -n "${1#*=}" ]] || { echo '缺少 --consumer-root' >&2; exit 1; }
      CONSUMER_ARGS+=(--consumer-root "${1#*=}"); shift ;;
    --knowledge)
      okf_require_knowledge_value "${2:-}"
      KNOWLEDGE_DIR="$2"
      shift 2
      ;;
    --knowledge=*)
      KNOWLEDGE_DIR="${1#*=}"
      okf_require_knowledge_value "$KNOWLEDGE_DIR"
      shift
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    -h | --help)
      usage
      exit 0
      ;;
    *)
      echo "未知参数: $1（支持 --knowledge PATH、--dry-run）" >&2
      exit 1
      ;;
  esac
done

resolve_okf_target "$KNOWLEDGE_DIR"

run_cmd() {
  local desc="$1"
  shift
  echo ""
  echo "=== ${desc} ==="
  printf ">>> "
  printf "%q " "$@"
  printf '\n'
  if [[ "$DRY_RUN" -eq 0 ]]; then
    "$@"
  fi
}

export DOCS_OKF_REPO_ABS="$repo_abs"
export KNOWLEDGE_VALIDATION_BASH="$BASH"
export PYTHONDONTWRITEBYTECODE=1
cd "$repo_abs"

echo "=== okf-refresh ==="
echo "repo_abs:      ${repo_abs}"
echo "DOC_DIR:        ${DOC_DIR}"
echo "KNOWLEDGE_DIR:  ${KNOWLEDGE_DIR}"
echo "AGENT_DIR:      ${AGENT_DIR}"
echo "OKF_SCRIPTS:    ${OKF_DIR}"
echo "KNOWLEDGE_TYPE: ${KNOWLEDGE_TYPE}"
if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "MODE:           dry-run（仅打印命令）"
fi

inject_args=(
  "$OKF_DIR/inject_frontmatter.py"
  --knowledge "$KNOWLEDGE_DIR"
)
if [[ "$DRY_RUN" -eq 1 ]]; then
  inject_args+=(--dry-run)
fi
run_cmd "inject_frontmatter" run_python "${inject_args[@]}"
run_cmd "validate-okf" "${BASH:-$(command -v bash)}" "$OKF_DIR/okf-validate.sh" --knowledge "$KNOWLEDGE_DIR" "${CONSUMER_ARGS[@]}"

echo ""
if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "=== okf-refresh 预览结束（未执行、未校验） ==="
else
  echo "=== okf-refresh 完成 ==="
fi
