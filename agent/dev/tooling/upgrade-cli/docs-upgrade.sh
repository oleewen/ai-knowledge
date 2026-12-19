#!/usr/bin/env bash
# 知识库升级：脚本负责 main 发布快照、版本/模式、批次清单与 scaffold；正文重填由 Skill 编排。
set -euo pipefail

readonly SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_AGENT_HOME="$SCRIPT_DIR"
while [[ "$_AGENT_HOME" != "/" && ! -d "$_AGENT_HOME/modules" ]]; do
  _AGENT_HOME="$(dirname "$_AGENT_HOME")"
done
readonly _AGENT_HOME
if [[ -f "$_AGENT_HOME/dev/tooling/tools/federation-write.py" ]]; then
  readonly FEDERATION_WRITE="$_AGENT_HOME/dev/tooling/tools/federation-write.py"
else
  readonly FEDERATION_WRITE="$_AGENT_HOME/scripts/tools/federation-write.py"
fi
if [[ -f "$_AGENT_HOME/modules/core/foundation/scripts/docs-core.sh" ]]; then
  # shellcheck disable=SC1090
  source "$_AGENT_HOME/modules/core/foundation/scripts/docs-core.sh"
elif [[ -f "$_AGENT_HOME/scripts/docs-core.sh" ]]; then
  # shellcheck disable=SC1090
  source "$_AGENT_HOME/scripts/docs-core.sh"
else
  echo "[ERROR] missing docs-core.sh under $_AGENT_HOME" >&2
  exit 1
fi
if [[ -f "$_AGENT_HOME/modules/core/foundation/scripts/lib/version.sh" ]]; then
  # shellcheck disable=SC1090
  source "$_AGENT_HOME/modules/core/foundation/scripts/lib/version.sh"
elif [[ -f "$_AGENT_HOME/scripts/lib/version.sh" ]]; then
  # shellcheck disable=SC1090
  source "$_AGENT_HOME/scripts/lib/version.sh"
else
  echo "[ERROR] missing version.sh under $_AGENT_HOME" >&2
  exit 1
fi
source "$SCRIPT_DIR/lib/source.sh"
source "$SCRIPT_DIR/lib/scan.sh"
source "$SCRIPT_DIR/lib/apply.sh"

export PYTHONDONTWRITEBYTECODE=1 KNOWLEDGE_VALIDATION_BASH="${BASH}" KNOWLEDGE_LINKS_V2=1
CHECK_COMPAT=0
ASSESSMENT=""
DRY_RUN=1
APPLY_SCAFFOLD=0
REWRITE_AGENT_PATHS=0
META_PATH_OVERRIDE=""
VERSION_OVERRIDE=""
MODE_OVERRIDE=""
BATCH_FILTER=""
LIST_VERSIONS=0
UPGRADE_STAMP=""
BACKUP_ROOT=""
BACKUP_SCAN_FILE=""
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
Usage: docs-upgrade.sh [--dry-run | --apply-scaffold | --rewrite-agent-paths] [--meta-path PATH]
       [--list-versions] [--version VERSION] [--mode incremental|full] [--batch BATCH]

在目标工程内读取 .docsconfig，固定使用元库 main 的发布快照，按批次对齐本层模板。
依赖 Bash 5+、Git 和 Agent 共享脚本；正文结构重填由 Skill/Agent 执行。

  --dry-run               只打印清单（默认）；不备份、不写盘、不建链、不重写路径
  --apply-scaffold        执行指定批次：备份、复制新增骨架、覆盖根 DESIGN.md；不自动合正文
  --rewrite-agent-paths   consumer 内容批：重填/迁移后对本批触达文件改写 agent 路径（须 --batch）
  --check-compat          独立只读兼容复核（诊断/后续门禁用）；不推进版本
  --assessment FILE       可选评估 JSON（旧基线字段已废止；过渡期不作为推进必要条件）
  --meta-path PATH        本次覆盖 meta 路径，不修改登记；使用 KNOWLEDGE_TYPE 目录
  --list-versions         列出 main 发布版本；默认推荐最高版本，不扫描/不写盘
  --version VERSION       指定 main 发布版本；不传时取最高版本
  --mode MODE             incremental（元库版间模板差）或 full（目标快照全树）
  --batch BATCH           内容批次（root / dir:<顶层目录>）或 global 最终收尾
  -h, --help              本帮助

--ref 已移除：升级固定 main，不能用 ref 改变对照线。
有 origin 时 fetch 后只用 origin/main；无 origin 时只用本地 main；fetch 失败即停。
meta 工作区未提交改动不参与升级；只读发布 commit 快照。
增量：比较 meta@DESIGN.version 与 meta@目标版本 的模板差；DESIGN.version 须存在于元库且为目标祖先；同版本禁止增量。
全量：按目标版本模板全树对齐；允许 DESIGN.version 缺失或元库无该发布；目标不得低于本库当前版本。
apply 时若只有一个内容批次可省略 --batch；有多个内容批次必须显式选择。
consumer 内容批 apply 后立即：.agents 软链、本批 ADD/OVERWRITE 路径改写、README 注记；
重填/迁移后须 --rewrite-agent-paths --batch BATCH（RESTRUCTURE+ENTITY_ALIGN+REQUIREMENT_ALIGN+ADD+OVERWRITE）。
meta 内容批不提前改写；路径收尾仅 global。
最终 global 批次幂等执行软链校正、全树 agent 路径改写与 README 注记。
已有 requirements/REQUIREMENT-* 优先按应用槽位 REQUIREMENT-EXAMPLE 迁移结构；通用示例不覆盖真实包。
scaffold 保留当前版本；全部批次与 global、受众 A/B 完成后可推进 DESIGN.version（过渡期不要求旧基线 assessment）。
不清空 DOC_DIR、不用元库覆盖 knowledge-links.yaml、不删除本库独有文件、不跟随软链。
模型契约见 references/upgrade-model.md。
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --check-compat) CHECK_COMPAT=1; shift ;;
    --assessment) shift; [[ -n "${1:-}" ]] || error "缺少 --assessment 值"; ASSESSMENT="$1"; shift ;;
    --dry-run) DRY_RUN=1; APPLY_SCAFFOLD=0; REWRITE_AGENT_PATHS=0; shift ;;
    --apply-scaffold)
      [[ "$REWRITE_AGENT_PATHS" == 0 ]] || error '--apply-scaffold 与 --rewrite-agent-paths 不能同时使用'
      APPLY_SCAFFOLD=1; DRY_RUN=0; shift
      ;;
    --rewrite-agent-paths)
      [[ "$APPLY_SCAFFOLD" == 0 ]] || error '--apply-scaffold 与 --rewrite-agent-paths 不能同时使用'
      REWRITE_AGENT_PATHS=1; DRY_RUN=0; shift
      ;;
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

if [[ -f "$_AGENT_HOME/dev/tooling/tools/upgrade-compat.py" ]]; then
  readonly COMPAT_TOOL="$_AGENT_HOME/dev/tooling/tools/upgrade-compat.py"
else
  readonly COMPAT_TOOL="$_AGENT_HOME/scripts/tools/upgrade-compat.py"
fi
if [[ "$CHECK_COMPAT" == 1 ]]; then
  [[ "$APPLY_SCAFFOLD" == 0 && "$REWRITE_AGENT_PATHS" == 0 && -z "$META_PATH_OVERRIDE" \
    && -z "$VERSION_OVERRIDE" && -z "$MODE_OVERRIDE" && -z "$BATCH_FILTER" && "$LIST_VERSIONS" == 0 ]] \
    || error 'check-compat 不能与模板写入、路径改写、版本/模式/批次或来源选择混用'
  compat_args=(--doc "$doc_abs")
  [[ -z "$ASSESSMENT" ]] || compat_args+=(--assessment "$ASSESSMENT")
  run_python -B "$COMPAT_TOOL" "${compat_args[@]}"
  exit $?
fi
[[ -z "$ASSESSMENT" ]] || error '--assessment 仅用于 --check-compat'
if [[ "$LIST_VERSIONS" == 1 ]]; then
  [[ "$APPLY_SCAFFOLD" == 0 && "$REWRITE_AGENT_PATHS" == 0 && -z "$VERSION_OVERRIDE" \
    && -z "$MODE_OVERRIDE" && -z "$BATCH_FILTER" ]] \
    || error '--list-versions 不能与 apply、--rewrite-agent-paths、--version、--mode 或 --batch 混用'
fi
if [[ "$APPLY_SCAFFOLD" == 1 && "$REWRITE_AGENT_PATHS" == 1 ]]; then
  error '--apply-scaffold 与 --rewrite-agent-paths 不能同时使用'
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
# 包升级计划与 --list-versions 一样在扫描和写盘前停止。
if [[ "$LIST_VERSIONS" == 1 || -n "${DOCS_UPGRADE_PACKAGE_PLAN_INSTALLED:-}" ]]; then
  exit 0
fi

scan_requirement_alignments
scan_entity_alignments
scan_upgrade_tree
filter_aligned_local_only
collect_batches

if [[ ( "$APPLY_SCAFFOLD" == 1 || "$REWRITE_AGENT_PATHS" == 1 ) && -z "$BATCH_FILTER" ]]; then
  BATCH_FILTER="$(resolve_single_batch)"
fi
if [[ -n "$BATCH_FILTER" ]]; then
  validate_batch "$BATCH_FILTER"
fi

print_upgrade_plan
compat_diagnostic
[[ ${#TYPE_CONFLICT_LIST[@]} -eq 0 ]] || error '路径类型冲突；请先决定迁移方案，本次未写入'

if [[ "$APPLY_SCAFFOLD" != '1' && "$REWRITE_AGENT_PATHS" != '1' ]]; then
  info "dry-run 完成；实跑请用 --apply-scaffold --batch BATCH（须 Skill 已取得当前批 C）；consumer 重填后还须 --rewrite-agent-paths --batch BATCH"
  exit 0
fi

if [[ "$REWRITE_AGENT_PATHS" == 1 ]]; then
  run_rewrite_agent_paths
  compat_diagnostic
  exit 0
fi

if [[ "$BATCH_FILTER" == 'global' ]]; then
  ensure_backup_root
  backup_existing_targets
  finish_global
else
  apply_scaffold
  if [[ "${KNOWLEDGE_TYPE:-}" != 'meta' ]]; then
    finish_consumer_batch_paths scaffold
  fi
  finish_batch
fi
compat_diagnostic
