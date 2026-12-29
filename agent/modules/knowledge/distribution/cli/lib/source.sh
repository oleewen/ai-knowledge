if ! declare -F resolve_python3 >/dev/null 2>&1; then
  _lib_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  _candidate="$_lib_dir"
  while [[ "$_candidate" != "/" && ! -f "$_candidate/modules/core/foundation/scripts/lib/bash.sh" ]]; do
    _candidate="$(dirname "$_candidate")"
  done
  _candidate="$_candidate/modules/core/foundation/scripts/lib/bash.sh"
  [[ -f "$_candidate" ]] && source "$_candidate"
fi
if ! declare -F resolve_python3 >/dev/null 2>&1; then
  resolve_python3() { printf '%s\n' "${KNOWLEDGE_PYTHON:-$(command -v python3)}"; }
fi
# 元库来源、main 发布线与版本快照；入口持有 META_* / VERSION_* 状态。

meta_worktree_dirty() {
  local repo="$1"
  [[ -n "$(git -C "$repo" status --porcelain 2>/dev/null || true)" ]]
}

# 升级固定 main。存在 origin 时必须先 fetch 并只用 origin/main；无远端时用本地 main。
resolve_main_ref() {
  local repo="$1" do_fetch="${2:-1}"
  if git -C "$repo" remote get-url origin >/dev/null 2>&1; then
    if [[ "$do_fetch" == 1 ]]; then
      git -C "$repo" fetch --quiet origin main \
        || error "无法 fetch origin main，拒绝使用陈旧本地分支: $repo"
    fi
    git -C "$repo" rev-parse --verify 'origin/main^{commit}' >/dev/null 2>&1 \
      || error "元库缺少 origin/main: $repo"
    META_MAIN_REF='origin/main'
  else
    git -C "$repo" rev-parse --verify 'refs/heads/main^{commit}' >/dev/null 2>&1 \
      || error "元库缺少本地 main: $repo"
    META_MAIN_REF='main'
  fi
  META_REVISION="$(git -C "$repo" rev-parse --verify "${META_MAIN_REF}^{commit}")"
}

source_accept_recorded_version() {
  version_normalize "$1"
}

# 仅列出首次切换以来已验证的四层发布点。
print_release_versions() {
  local design_file="${doc_abs%/}/DESIGN.md" current=''
  local sha subject raw version recommended line
  local -A seen=()
  local -a rows=() sorted=()
  if [[ -f "$design_file" ]]; then
    current="$(sed -n 's/^version:[[:space:]]*\([^[:space:]]*\).*/\1/p' "$design_file" | head -1)"
    [[ -z "$current" ]] || current="$(source_accept_recorded_version "$current")" \
      || error "DESIGN.md 版本格式无效: $current"
  fi
  while IFS=$'\t' read -r sha subject; do
    [[ "$subject" == docs-publish:\ version\ * ]] || continue
    raw="${subject#docs-publish: version }"
    version="$(source_accept_recorded_version "$raw" 2>/dev/null || true)"
    [[ -n "$version" ]] || continue
    [[ -n "${seen[$version]:-}" ]] && continue
    seen[$version]=1
    rows+=("$version"$'\t'"$sha"$'\t'"$subject")
  done < <(version_history "$META_GIT_REPO" "$META_REVISION")
  [[ ${#rows[@]} -gt 0 ]] || error "元库 main 缺少 docs-publish 发布提交: $META_MAIN_REF"
  while IFS= read -r line; do sorted+=("$line"); done < <(printf '%s\n' "${rows[@]}" | sort -t. -k1,1nr -k2,2nr -k3,3nr)
  recommended="${sorted[0]%%$'\t'*}"
  printf 'main_ref=%s\n' "$META_MAIN_REF"
  printf 'revision=%s\n' "$META_REVISION"
  printf 'available_versions:\n'
  for line in "${sorted[@]}"; do
    printf '  %s\n' "$line"
  done
  printf 'recommended_version=%s\n' "$recommended"
  printf 'current_version=%s\n' "${current:-unversioned}"
}

detect_version_range() {
  local docs_root="${1:?docs_root}"
  local design_file="${docs_root%/}/DESIGN.md"
  local current='' latest target current_sha='' target_sha
  if [[ -f "$design_file" ]]; then
    current="$(sed -n 's/^version:[[:space:]]*\([^[:space:]]*\).*/\1/p' "$design_file" | head -1)"
    [[ -z "$current" ]] || current="$(source_accept_recorded_version "$current")" \
      || error "DESIGN.md 版本格式无效: $current"
  fi
  if [[ -n "$VERSION_OVERRIDE" ]]; then
    target="$(source_accept_recorded_version "$VERSION_OVERRIDE")" \
      || error "目标版本格式无效: $VERSION_OVERRIDE"
  else
    target="$(version_latest_from_log "$META_GIT_REPO" "$META_REVISION" || true)"
    [[ -n "$target" ]] || error "元库 main 缺少目标版本发布提交: $META_MAIN_REF"
  fi
  target_sha="$(version_commit_sha "$META_GIT_REPO" "$target" "$META_REVISION" || true)"
  [[ -n "$target_sha" ]] || error "元库 main 找不到目标版本发布提交: $target"
  [[ -z "$current" ]] || current_sha="$(version_commit_sha "$META_GIT_REPO" "$current" "$META_REVISION" || true)"

  [[ -n "$current_sha" ]] || error "基线不明，须先用 kb-upgrade 核实来源和完整提交迁移"
  VERSION_FROM="$current"
  VERSION_FROM_SHA="$current_sha"
  batch_transaction check || error "库身份或基线提交不符"

  if [[ -n "$current" ]] && version_compare "$current" "$target"; then
    error "目标版本低于当前版本，拒绝升级: $current -> $target"
  fi

  if [[ "$UPGRADE_MODE" == auto ]]; then
    if [[ -z "$current" || "$current" == "$target" ]]; then
      UPGRADE_MODE=full
    else
      UPGRADE_MODE=incremental
    fi
  fi
  case "$UPGRADE_MODE" in
    incremental|full) ;;
    *) error "升级模式无效: $UPGRADE_MODE（仅 incremental/full）" ;;
  esac

  if [[ "$UPGRADE_MODE" == incremental ]]; then
    [[ -n "$current" ]] || error "增量升级需要本库 DESIGN.md version"
    [[ "$current" != "$target" ]] \
      || error "同版本禁止增量，请改用 full: $current"
    [[ -n "$current_sha" ]] || error "元库 main 找不到 DESIGN.version 对应发布提交: $current"
    git -C "$META_GIT_REPO" merge-base --is-ancestor "$current_sha" "$target_sha" \
      || error "DESIGN.version 不是目标版本的祖先，拒绝增量升级: $current -> $target"
  fi

  VERSION_TO="$target"
  VERSION_TO_SHA="$target_sha"
  if [[ "$UPGRADE_MODE" == incremental ]]; then
    info "模板增量: $VERSION_FROM -> $VERSION_TO (${current_sha}..${target_sha})"
  else
    info "全量升级: ${VERSION_FROM:-unversioned} -> $VERSION_TO (from_sha=${current_sha:-missing}; to_sha=$target_sha)"
  fi
}

version_path_changed() {
  local rel="$1"
  [[ "$UPGRADE_MODE" == full ]] && return 0
  [[ -z "$VERSION_FROM_SHA" ]] && return 0
  local rc=0
  git -C "$META_GIT_REPO" diff --quiet "$VERSION_FROM_SHA" "$VERSION_TO_SHA" -- "$META_DOC_DIR/$rel" || rc=$?
  case "$rc" in
    0) return 1 ;;
    1) return 0 ;;
    *) error "无法计算元库版本差异: $rel (git diff=$rc)" ;;
  esac
}

resolve_knowledge_tree() {
  local meta_path="$1"
  local meta_repo="$2"
  local work
  if [[ -e "$meta_path/.git" ]]; then
    if meta_worktree_dirty "$meta_path"; then
      warn "meta 工作区有未提交改动，已忽略；只读 main 发布快照: ${meta_path}"
    fi
    work="$(mktemp -d "${TMPDIR:-/tmp}/docs-upgrade-meta.XXXXXX")"
    META_ROOT="$work"
    META_CLEANUP="$work"
    META_GIT_REPO="$meta_path"
    resolve_main_ref "$meta_path" 1
    if [[ "$LIST_VERSIONS" == 1 ]]; then
      print_release_versions
      return 0
    fi
    detect_version_range "$doc_abs"
    git -C "$meta_path" archive "${VERSION_TO_SHA:-$META_REVISION}" | tar -x -C "$work"
  elif [[ -d "$meta_path" && ( -d "$meta_path/application" || -d "$meta_path/system" || -d "$meta_path/business" || -d "$meta_path/enterprise" ) ]]; then
    error "版本升级要求 Git 元库且 main 可解析: ${meta_path}"
  elif [[ -n "$meta_repo" ]]; then
    work="$(mktemp -d "${TMPDIR:-/tmp}/docs-upgrade-clone.XXXXXX")"
    info ">>> clone ${meta_repo} @ main -> ${work}"
    META_CLONE_CLEANUP="$work"
    git clone --quiet --branch main "$meta_repo" "$work" \
      || error "无法 clone 元库 main: $meta_repo"
    META_GIT_REPO="$work"
    resolve_main_ref "$work" 0
    if [[ "$LIST_VERSIONS" == 1 ]]; then
      print_release_versions
      return 0
    fi
    detect_version_range "$doc_abs"
    META_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/docs-upgrade-meta.XXXXXX")"
    META_CLEANUP="$META_ROOT"
    git -C "$work" archive "${VERSION_TO_SHA:-$META_REVISION}" | tar -x -C "$META_ROOT"
  else
    error "meta path 不可用且无 repository: path=${meta_path}"
  fi
}

resolve_meta_root() {
  local links_file="$1"
  local -a paths=() repos=() doc_dirs=() apps=() labels=() types=()
  local i meta_idx=-1 meta_count=0
  local meta_path meta_repo meta_doc_dir

  if [[ -n "$META_PATH_OVERRIDE" ]]; then
    if [[ "$META_PATH_OVERRIDE" == '${WORK_SPACE}' || "$META_PATH_OVERRIDE" == '${WORK_SPACE}/'* ]]; then
      meta_path="$(knowledge_link_expand_stored_path "$META_PATH_OVERRIDE" "$links_file")"
    else
      local stored_override
      stored_override="$(knowledge_link_stored_path_from_absolute "$META_PATH_OVERRIDE" "$links_file")"
      meta_path="$(knowledge_link_expand_stored_path "$stored_override" "$links_file")"
    fi
    meta_repo=""
    meta_doc_dir="${KNOWLEDGE_TYPE}"
  else
    [[ -f "$links_file" ]] || error "缺少 knowledge-links.yaml: $links_file（请先装机或补 type: meta）"
    knowledge_links_load_into_arrays "$links_file" paths repos doc_dirs apps labels types
    for ((i = 0; i < ${#types[@]}; i++)); do
      if [[ "${types[i]}" == 'meta' ]]; then
        meta_count=$((meta_count + 1))
        meta_idx=$i
      fi
    done
    [[ "$meta_count" -eq 1 ]] || error "须恰好一条 type: meta（当前 ${meta_count}）。可 --meta-path 覆盖，或修复 links / 重跑 docs-install upsert"
    meta_path="$(knowledge_link_expand_stored_path "${paths[meta_idx]}" "$links_file")"
    meta_repo="${repos[meta_idx]}"
    meta_doc_dir="${doc_dirs[meta_idx]:-$KNOWLEDGE_TYPE}"
  fi

  [[ "$meta_doc_dir" == "$KNOWLEDGE_TYPE" ]] \
  || error "元库模板目录与本库层级不一致: dir=${meta_doc_dir} KNOWLEDGE_TYPE=${KNOWLEDGE_TYPE}；请修正 knowledge-links.yaml 中 type: meta 条目的 dir"
  META_DOC_DIR="$meta_doc_dir"
  META_ORIGIN="${meta_repo:-$meta_path}"
  resolve_knowledge_tree "$meta_path" "$meta_repo"
  if [[ "$LIST_VERSIONS" == 1 ]]; then
    return 0
  fi
  META_SRC="${META_ROOT%/}/${META_DOC_DIR}"
  [[ -d "$META_SRC" ]] || error "元库缺少模板目录: $META_SRC"
  info "结构源: $META_SRC"
}

batch_transaction() {
  PYTHONPATH="$_AGENT_HOME${PYTHONPATH:+:$PYTHONPATH}" run_python -B -m modules.knowledge.distribution.batch \
    "$1" "$repo_abs" "$META_GIT_REPO" "$VERSION_FROM" "$VERSION_FROM_SHA" "${BATCH_STAGE:-}" \
    "$VERSION_TO" "$VERSION_TO_SHA" "$UPGRADE_MODE"
}

cleanup() {
  if [[ -n "${BATCH_STAGE:-}" && -d "$BATCH_STAGE" ]]; then
    rm -rf "$BATCH_STAGE"
  fi
  if [[ -n "${BACKUP_SCAN_FILE:-}" && -f "$BACKUP_SCAN_FILE" ]]; then
    rm -f "$BACKUP_SCAN_FILE"
  fi
  if [[ -n "${META_CLEANUP:-}" && -d "$META_CLEANUP" ]]; then
    rm -rf "$META_CLEANUP"
  fi
  if [[ -n "${META_CLONE_CLEANUP:-}" && -d "$META_CLONE_CLEANUP" ]]; then
    rm -rf "$META_CLONE_CLEANUP"
  fi
}
