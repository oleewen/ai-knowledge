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
# 写盘与原字节备份；入口持有 BACKUP_ROOT。

backup_file_to_stamp() {
  local src="$1" rel="$2" dst="${BACKUP_ROOT}/$2"
  [[ -f "$src" ]] || return 0
  path_is_or_under_symlink "$doc_abs" "$rel" && return 0
  # 同次运行只保留第一份原文；不让后续写入覆盖备份。
  [[ ! -e "$dst" ]] || return 0
  mkdir -p "$(dirname "$dst")"
  cp "$src" "$dst"
}

ensure_backup_root() {
  UPGRADE_STAMP="$(date +%Y-%m-%d_%H-%M-%S)"
  mkdir -p "${repo_abs%/}/.docs-init"
  BACKUP_ROOT="$(mktemp -d "${repo_abs%/}/.docs-init/upgrade-${UPGRADE_STAMP}-XXXXXX")"
  info "备份根: $BACKUP_ROOT"
}

backup_existing_targets() {
  local file rel
  # 文本安全超集：覆盖全树路径重写和根 README 注记，也包含未实际改动的文本。
  # 排除目录与共享重写一致；find 不跟随软链，新 scaffold 尚不存在。
  # 先同步枚举并检查退出码；进程替换会吞掉 find 的失败状态。
  BACKUP_SCAN_FILE="$(mktemp "${TMPDIR:-/tmp}/docs-upgrade-backup-files.XXXXXX")"
  if ! find "$doc_abs" \
    \( -name node_modules -o -name .git -o -name __pycache__ -o -name .venv \
    -o -name .cache -o -name dist -o -name build -o -name target \) \
    -prune -o -type f -print0 >"$BACKUP_SCAN_FILE"; then
    error "无法枚举备份文件，停止升级: $doc_abs"
  fi
  while IFS= read -r -d '' file; do
    is_text_file "$file" || continue
    rel="${file#"${doc_abs%/}/"}"
    backup_file_to_stamp "$file" "$rel"
  done <"$BACKUP_SCAN_FILE"
  for rel in "${RESTRUCTURE_LIST[@]+"${RESTRUCTURE_LIST[@]}"}" "${OVERWRITE_LIST[@]+"${OVERWRITE_LIST[@]}"}"; do
    backup_file_to_stamp "${doc_abs%/}/$rel" "$rel"
  done
}

apply_scaffold() {
  local rel src dst
  ensure_backup_root
  # 全部备份成功后，才开始第一次目标写入。
  backup_existing_targets
  # 与原文备份分开，随机目录避免占用本库合法文件名；失败后保留现场。
  local handoff
  handoff="$(mktemp -d "$BACKUP_ROOT/.source-XXXXXX")"
  mkdir "$handoff/templates"
  cp -R "$META_SRC/." "$handoff/templates/"
  {
    printf 'source=%s\n' "${META_GIT_REPO:-$META_ROOT}"
    printf 'origin=%s\n' "$META_ORIGIN"
    printf 'main_ref=%s\n' "$META_MAIN_REF"
    printf 'revision=%s\n' "${VERSION_TO_SHA:-${META_REVISION:-unversioned}}"
    printf 'requested_version=%s\n' "${VERSION_OVERRIDE:-latest}"
    printf 'mode=%s\nbatch=%s\n' "$UPGRADE_MODE" "$BATCH_FILTER"
    printf 'layer=%s\nfrom=%s\nto=%s\n' "$META_DOC_DIR" "$VERSION_FROM" "$VERSION_TO"
    printf '\n[restructure]\n'
    printf '%s\n' "${RESTRUCTURE_LIST[@]}"
    printf '\n[entity-align]\n'
    printf '%s\n' "${ENTITY_ALIGN_LIST[@]}"
    printf '\n[entity-compliant]\n'
    printf '%s\n' "${ENTITY_COMPLIANT_LIST[@]}"
    printf '\n[entity-blocked]\n'
    printf '%s\n' "${ENTITY_BLOCK_LIST[@]}"
    printf '\n[requirement-align]\n'
    printf '%s\n' "${REQUIREMENT_ALIGN_LIST[@]}"
    printf '\n[requirement-compliant]\n'
    printf '%s\n' "${REQUIREMENT_COMPLIANT_LIST[@]}"
    printf '\n[requirement-blocked]\n'
    printf '%s\n' "${REQUIREMENT_BLOCK_LIST[@]}"
  } > "$handoff/source.txt"
  info "重填交接: $handoff"

  for rel in "${ADD_LIST[@]+"${ADD_LIST[@]}"}" "${OVERWRITE_LIST[@]+"${OVERWRITE_LIST[@]}"}"; do
    [[ "$(rel_batch "$rel")" == "$BATCH_FILTER" ]] || continue
    if is_legacy_federal_slot_rel "$rel"; then
      warn "跳过遗留槽位骨架（不应出现在新增/覆盖桶）: $rel"
      continue
    fi
    if path_is_or_under_symlink "$doc_abs" "$rel"; then
      warn "跳过软链路径骨架: $rel"
      continue
    fi
    if [[ "$rel" == 'README.md' && "$KNOWLEDGE_TYPE" == 'application' ]]; then
      src="$(meta_src_for_local_rel "$META_SRC" 'README.md' || true)"
    else
      src="$META_SRC/$rel"
    fi
    [[ -n "$src" && -f "$src" ]] || continue
    dst="${doc_abs%/}/$rel"
    mkdir -p "$(dirname "$dst")"
    if is_root_design_rel "$rel" && [[ -n "$VERSION_FROM" ]]; then
      # scaffold 不是整单完成；保留基线，避免重试漏掉尚未完成的正文重填。
      awk -v version="$VERSION_FROM" '/^version:/ { print "version: " version; next } { print }' "$src" >"$dst"
    else
      cp "$src" "$dst"
    fi
    if is_root_design_rel "$rel"; then
      info "整文件覆盖: $rel"
    else
      info "写入骨架: $rel"
    fi
  done
}

finish_batch() {
  if [[ "${KNOWLEDGE_TYPE:-}" == 'meta' ]]; then
    info "批次 ${BATCH_FILTER} 骨架/整文件覆盖完成。请完成本批结构重填、实体迁移与未落位处置后，再进入下一批（meta 路径收尾仅在 global）。"
  else
    info "批次 ${BATCH_FILTER} 骨架/整文件覆盖与 scaffold 路径收尾完成。请完成本批结构重填、实体迁移与未落位处置后，运行 --rewrite-agent-paths --batch ${BATCH_FILTER}，再进入下一批。"
  fi
}

# 本批相对路径去重；参数：batch rel...
collect_batch_rels() {
  local batch="${1:?}"
  shift
  local rel
  declare -A seen=()
  COLLECTED_RELS=()
  for rel in "$@"; do
    [[ -n "$rel" ]] || continue
    [[ "$(rel_batch "$rel")" == "$batch" ]] || continue
    [[ -z "${seen[$rel]:-}" ]] || continue
    seen[$rel]=1
    COLLECTED_RELS+=("$rel")
  done
}

# scaffold 后第一次：本批 ADD + OVERWRITE
collect_scaffold_rewrite_rels() {
  local batch="${1:?}"
  collect_batch_rels "$batch" \
    "${ADD_LIST[@]+"${ADD_LIST[@]}"}" \
    "${OVERWRITE_LIST[@]+"${OVERWRITE_LIST[@]}"}"
}

# 重填后第二次：RESTRUCTURE + ENTITY_ALIGN 实体 + ADD + OVERWRITE
collect_paths_rewrite_rels() {
  local batch="${1:?}" pair sample entity
  local -a entity_rels=()
  for pair in \
    "${ENTITY_ALIGN_LIST[@]+"${ENTITY_ALIGN_LIST[@]}"}" \
    "${REQUIREMENT_ALIGN_LIST[@]+"${REQUIREMENT_ALIGN_LIST[@]}"}"; do
    IFS=$'\t' read -r sample entity <<<"$pair"
    [[ -n "$entity" ]] || continue
    entity_rels+=("$entity")
  done
  collect_batch_rels "$batch" \
    "${ADD_LIST[@]+"${ADD_LIST[@]}"}" \
    "${OVERWRITE_LIST[@]+"${OVERWRITE_LIST[@]}"}" \
    "${RESTRUCTURE_LIST[@]+"${RESTRUCTURE_LIST[@]}"}" \
    "${entity_rels[@]+"${entity_rels[@]}"}"
}

ensure_consumer_agents_symlink() {
  [[ -n "${AGENT_ROOT:-}" && -n "${AGENT_DIR:-}" ]] \
    || error "缺少 AGENT_ROOT/AGENT_DIR，无法建 .agents 软链。请先 docs-install --scope=config 或补充 .docsconfig。"
  ensure_docs_agents_symlink "$doc_abs" "$AGENT_ROOT" "$AGENT_DIR" 0 \
    || error "创建/校正 .agents 软链失败"
}

rewrite_agent_paths_for_rels() {
  local mode="${1:?}"
  shift
  local rel f count=0 candidates=$#
  info ">>> 重写本批 agent 路径（模式=${mode}；候选 ${candidates} 个文件）"
  for rel in "$@"; do
    f="${doc_abs%/}/$rel"
    [[ -f "$f" && ! -L "$f" ]] || continue
    rewrite_agent_path_segment_in_file "$f" "$doc_abs" "$mode" || return $?
    count=$((count + 1))
  done
  info "  本批已处理 ${count} 个文件"
}

inject_consumer_readme_note() {
  local readme="${doc_abs%/}/README.md"
  if [[ -f "$readme" && ! -L "$readme" ]]; then
    inject_readme_agent_note "$readme" consumer
  fi
}

# consumer 内容批：ensure 软链 + 按 rel 列表改写 + README 注记（meta 不调用）
finish_consumer_batch_paths() {
  local phase="${1:?}" # scaffold | rewrite-paths
  local -a rels=()
  ensure_consumer_agents_symlink
  COLLECTED_RELS=()
  if [[ "$phase" == 'scaffold' ]]; then
    collect_scaffold_rewrite_rels "$BATCH_FILTER"
  else
    collect_paths_rewrite_rels "$BATCH_FILTER"
  fi
  rels=("${COLLECTED_RELS[@]+"${COLLECTED_RELS[@]}"}")
  rewrite_agent_paths_for_rels consumer "${rels[@]+"${rels[@]}"}"
  inject_consumer_readme_note
  info "consumer 批次路径收尾完成（phase=${phase}；batch=${BATCH_FILTER}）"
}

run_rewrite_agent_paths() {
  [[ "${KNOWLEDGE_TYPE:-}" != 'meta' ]] \
    || error "meta 库不做内容批路径提前改写；请在全部内容批完成后执行 --apply-scaffold --batch global"
  [[ -n "$BATCH_FILTER" ]] || error "--rewrite-agent-paths 必须指定 --batch（内容批次）"
  [[ "$BATCH_FILTER" != 'global' ]] \
    || error "--rewrite-agent-paths 不用于 global；请用 --apply-scaffold --batch global"
  ensure_backup_root
  COLLECTED_RELS=()
  collect_paths_rewrite_rels "$BATCH_FILTER"
  local rel
  for rel in "${COLLECTED_RELS[@]+"${COLLECTED_RELS[@]}"}"; do
    backup_file_to_stamp "${doc_abs%/}/$rel" "$rel"
  done
  local readme="${doc_abs%/}/README.md"
  if [[ -f "$readme" && ! -L "$readme" ]]; then
    backup_file_to_stamp "$readme" "README.md"
  fi
  finish_consumer_batch_paths rewrite-paths
}

finish_global() {
  local mode='consumer' readme="${doc_abs%/}/README.md"
  info "执行最终全局路径收尾（幂等兜底）。"

  # 空骨架桶也收尾；dry-run 已由入口退出。
  [[ "${KNOWLEDGE_TYPE:-}" == 'meta' ]] && mode='meta'
  if [[ "$mode" != 'meta' ]]; then
    ensure_consumer_agents_symlink
  fi
  info ">>> 重写知识库 agent 路径（模式=${mode}；全树）"
  rewrite_agent_path_segment_in_tree "$doc_abs" "$mode"
  if [[ -f "$readme" && ! -L "$readme" ]]; then
    inject_readme_agent_note "$readme" "$mode"
  fi
  info "agent 路径重写完成（模式=${mode}；与 docs-install 同实现）。"
  if [[ -n "$VERSION_TO" ]]; then
    info "DESIGN.version 暂保留为 ${VERSION_FROM:-unversioned}；全部批次、global 与受众 A/B 完成后，才可更新为 ${VERSION_TO}。"
  fi
}
