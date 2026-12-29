#!/usr/bin/env bash
# 只读发布点与批次预览。升级写入统一走 kb-upgrade。
set -euo pipefail

readonly SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_AGENT_HOME="$SCRIPT_DIR"
while [[ "$_AGENT_HOME" != "/" && ! -d "$_AGENT_HOME/modules" ]]; do
  _AGENT_HOME="$(dirname "$_AGENT_HOME")"
done
readonly _AGENT_HOME
if [[ -f "$_AGENT_HOME/modules/core/foundation/scripts/lib/docs-core.sh" ]]; then
  # shellcheck disable=SC1090
  source "$_AGENT_HOME/modules/core/foundation/scripts/lib/docs-core.sh"
else
  echo "[ERROR] missing docs-core.sh under $_AGENT_HOME" >&2
  exit 1
fi
if [[ -f "$_AGENT_HOME/modules/core/foundation/scripts/lib/version.sh" ]]; then
  # shellcheck disable=SC1090
  source "$_AGENT_HOME/modules/core/foundation/scripts/lib/version.sh"
else
  echo "[ERROR] missing version.sh under $_AGENT_HOME" >&2
  exit 1
fi
source "$SCRIPT_DIR/lib/source.sh"
source "$SCRIPT_DIR/lib/scan.sh"
export PYTHONDONTWRITEBYTECODE=1 KNOWLEDGE_VALIDATION_BASH="${BASH}" KNOWLEDGE_LINKS_V2=1
META_PATH_OVERRIDE=""
VERSION_OVERRIDE=""
MODE_OVERRIDE=""
BATCH_FILTER=""
LIST_VERSIONS=0
META_ROOT=""
META_SRC=""
META_DOC_DIR=""
META_CLEANUP=""
META_CLONE_CLEANUP=""
META_GIT_REPO=""
META_REVISION=""
META_MAIN_REF=""
META_ORIGIN=""
VERSION_FROM=""
VERSION_TO=""
VERSION_FROM_SHA=""
VERSION_TO_SHA=""
UPGRADE_MODE=""
declare -a BATCHES=()

usage() {
  cat <<'EOF'
Usage: docs-upgrade.sh [--dry-run | --list-versions] [--meta-path PATH]
       [--version VERSION] [--mode incremental|full] [--batch BATCH]

默认只读预览 main 发布快照的批次差异。升级写入请使用 kb-upgrade 重新预览并核准。
  --dry-run          预览差异，不修改消费库
  --list-versions    仅列出发布版本
  --meta-path PATH   本次使用的元库路径
  --version VERSION  目标版本，默认最高版本
  --mode MODE        incremental 比较版本差异，full 对照目标版本全树
  --batch BATCH      仅显示 root、dir:<顶层目录> 或 global
  -h, --help         显示本帮助
EOF
}

for arg in "$@"; do
  case "$arg" in
    --apply-scaffold|--rewrite-agent-paths) error "$arg 已停用，升级写入请使用 kb-upgrade" ;;
  esac
done

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) shift ;;
    --meta-path)
      shift
      [[ -n "${1:-}" ]] || error "缺少 --meta-path 值"
      META_PATH_OVERRIDE="$1"
      shift
      ;;
    --list-versions) LIST_VERSIONS=1; shift ;;
    --version)
      shift
      [[ -n "${1:-}" ]] || error "缺少 --version 值"
      VERSION_OVERRIDE="$1"
      shift
      ;;
    --mode)
      shift
      [[ -n "${1:-}" ]] || error "缺少 --mode 值"
      case "$1" in
        incremental|full) MODE_OVERRIDE="$1" ;;
        *) error "--mode 仅支持 incremental/full: $1" ;;
      esac
      shift
      ;;
    --batch)
      shift
      [[ -n "${1:-}" ]] || error "缺少 --batch 值"
      BATCH_FILTER="$1"
      shift
      ;;
    --ref)
      error "--ref 已移除：升级固定 main，请用 --version 选择发布版本"
      ;;
    -h|--help) usage; exit 0 ;;
    *) error "未知参数: $1" ;;
  esac
done

trap cleanup EXIT

docsconfig_bootstrap_validate
repo_abs="$(docsconfig_repo_abs)"
doc_abs="$(docsconfig_doc_abs)"
[[ -n "${KNOWLEDGE_TYPE:-}" ]] || error ".docsconfig 缺少 KNOWLEDGE_TYPE"
UPGRADE_MODE="${MODE_OVERRIDE:-auto}"

readonly COMPAT_TOOL="$SCRIPT_DIR/../upgrade-compat.py"
if [[ "$LIST_VERSIONS" == 1 ]]; then
  [[ -z "$VERSION_OVERRIDE" && -z "$MODE_OVERRIDE" && -z "$BATCH_FILTER" ]] \
    || error '--list-versions 不能与 --version、--mode 或 --batch 混用'
fi

compat_diagnostic() {
  info "兼容诊断（不等于模板或整体升级完成）"
  run_python -B "$COMPAT_TOOL" --doc "$doc_abs" --diagnostic || warn '兼容诊断未完成；保留待核实，不推定通过'
}

LINKS_FILE="${doc_abs%/}/knowledge-links.yaml"
declare -a ADD_LIST=() SKIP_LIST=() RESTRUCTURE_LIST=() OVERWRITE_LIST=() LOCAL_ONLY_LIST=()
declare -a ENTITY_ALIGN_LIST=() ENTITY_COMPLIANT_LIST=() ENTITY_BLOCK_LIST=()
declare -a REQUIREMENT_ALIGN_LIST=() REQUIREMENT_COMPLIANT_LIST=() REQUIREMENT_BLOCK_LIST=()
declare -a IGNORED_SLOT_DIRS=() SKIP_SYMLINK_LIST=()
declare -a TYPE_CONFLICT_LIST=()
declare -A IGNORED_SLOT_SEEN=() SKIP_SYMLINK_SEEN=()

resolve_meta_root "$LINKS_FILE"
if [[ "$LIST_VERSIONS" == 1 ]]; then
  exit 0
fi

scan_requirement_alignments
scan_entity_alignments
scan_upgrade_tree
filter_aligned_local_only
collect_batches

if [[ -n "$BATCH_FILTER" ]]; then
  validate_batch "$BATCH_FILTER"
fi

print_upgrade_plan
compat_diagnostic
[[ ${#TYPE_CONFLICT_LIST[@]} -eq 0 ]] || error '路径类型冲突；请先决定迁移方案，本次未写入'

info "只读预览完成，升级写入请使用 kb-upgrade 重新预览并核准"
