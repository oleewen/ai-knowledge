#!/usr/bin/env bash
set -euo pipefail

# OKF bundle 本地校验入口。须有效 .docsconfig（含 KNOWLEDGE_TYPE、AGENT_DIR）。
# 用法: bash {DOC_DIR}/{AGENT_DIR}/skills/docs-okf/scripts/okf-validate.sh [--knowledge PATH] [--consumer-root PATH ...]

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RESOLVE="${SCRIPT_DIR}/resolve-okf-paths.sh"

KNOWLEDGE_DIR=""
CONSUMER_ARGS=()

usage() {
  cat <<EOF
用法: bash {DOC_DIR}/{AGENT_DIR}/skills/docs-okf/scripts/okf-validate.sh [--knowledge PATH] [--consumer-root PATH ...]

调用统一核心校验实体、关系、引用与联邦范围。knowledge 默认为 {DOC_DIR}/knowledge；--knowledge 可覆盖为仓库相对完整路径。
KNOWLEDGE_TYPE、AGENT_DIR 必填。meta 模式从 knowledge 末级目录名推断逻辑层。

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
    -h | --help)
      usage
      exit 0
      ;;
    *)
      echo "未知参数: $1（支持 --knowledge PATH）" >&2
      exit 1
      ;;
  esac
done

resolve_okf_target "$KNOWLEDGE_DIR"
cd "$repo_abs" || exit 1
export DOCS_OKF_REPO_ABS="$repo_abs"
export PYTHONDONTWRITEBYTECODE=1
export KNOWLEDGE_VALIDATION_BASH="$BASH"

echo "=== validate-okf ==="
echo "repo_abs:      ${repo_abs}"
echo "DOC_DIR:        ${DOC_DIR}"
echo "KNOWLEDGE_DIR:  ${KNOWLEDGE_DIR}"
echo "AGENT_DIR:      ${AGENT_DIR}"
echo "OKF_SCRIPTS:    ${OKF_DIR}"
echo "KNOWLEDGE_TYPE: ${KNOWLEDGE_TYPE}"
echo ""

run_python "$OKF_DIR/validate_bundle.py" --knowledge "$KNOWLEDGE_DIR" --repo "$repo_abs" "${CONSUMER_ARGS[@]}"
