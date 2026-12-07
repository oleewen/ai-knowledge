# 扫描、分类与动作清单；不写入目标文件。

normalize_text() {
  local f="$1"
  [[ -f "$f" ]] || return 1
  if command -v perl >/dev/null 2>&1; then
    perl -pe 's/\r\n/\n/g; s/\r/\n/g; s/[ \t]+$//g' "$f"
  else
    tr -d '\r' <"$f" | sed -E 's/[[:blank:]]+$//'
  fi
}

files_equal_normalized() {
  local a="$1" b="$2"
  [[ -f "$a" && -f "$b" ]] || return 1
  local ha hb
  ha="$(normalize_text "$a" | shasum -a 256 | awk '{print $1}')"
  hb="$(normalize_text "$b" | shasum -a 256 | awk '{print $1}')"
  [[ "$ha" == "$hb" ]]
}

# 顶层遗留联邦槽位名（不含 application-slots / system-slots）
is_legacy_federal_slot_rel() {
  local rel="$1"
  local top="${rel%%/*}"
  case "$top" in
    application-slots|system-slots) return 1 ;;
    application-*|system-*) return 0 ;;
  esac
  return 1
}

# 根级 DESIGN.md：元库模板 SSOT；已改则整文件覆盖（不走 H2 结构重填）
is_root_design_rel() {
  [[ "$1" == 'DESIGN.md' ]]
}

is_excluded_meta_rel() {
  local rel="$1"
  is_legacy_federal_slot_rel "$rel" && return 0
  case "$rel" in
    knowledge-links.yaml) return 0 ;;
    README-s.md|README-c.md) return 0 ;;
  esac
  return 1
}

note_ignored_legacy_slot_dir() {
  local rel="$1" top
  is_legacy_federal_slot_rel "$rel" || return 0
  top="${rel%%/*}"
  [[ -n "${IGNORED_SLOT_SEEN[$top]:-}" ]] && return 0
  IGNORED_SLOT_SEEN["$top"]=1
  IGNORED_SLOT_DIRS+=("$top")
}

# 路径自身或任一已存在祖先为软链 → 跳过
path_is_or_under_symlink() {
  local root="$1" rel="$2"
  local cur="${root%/}" part rest="$rel"
  [[ -z "$rel" ]] && return 1
  while [[ -n "$rest" ]]; do
    part="${rest%%/*}"
    if [[ "$rest" == */* ]]; then
      rest="${rest#*/}"
    else
      rest=""
    fi
    cur="${cur}/${part}"
    if [[ -L "$cur" ]]; then
      return 0
    fi
    [[ -e "$cur" ]] || return 1
  done
  return 1
}

example_entity_mapping() {
  local example_rel="$1" pair sample entity
  for pair in \
    "${ENTITY_ALIGN_LIST[@]+"${ENTITY_ALIGN_LIST[@]}"}" \
    "${ENTITY_COMPLIANT_LIST[@]+"${ENTITY_COMPLIANT_LIST[@]}"}"; do
    IFS=$'\t' read -r sample entity <<<"$pair"
    [[ "$sample" == "$example_rel" || "$sample" == "$example_rel/"* ]] || continue
    printf '%s\n' "$entity"
    return 0
  done
  return 1
}

# 需求包示例：已有真实包时，通用 requirements/REQUIREMENT-EXAMPLE 不再补骨架。
requirement_package_instance_for_example() {
  local example_rel="$1" pair target pkg peer name
  [[ "$example_rel" == requirements/REQUIREMENT-EXAMPLE || "$example_rel" == requirements/REQUIREMENT-EXAMPLE/* ]] || return 1
  for pair in \
    "${REQUIREMENT_ALIGN_LIST[@]+"${REQUIREMENT_ALIGN_LIST[@]}"}" \
    "${REQUIREMENT_COMPLIANT_LIST[@]+"${REQUIREMENT_COMPLIANT_LIST[@]}"}"; do
    target="${pair#*$'\t'}"
    [[ "$target" == requirements/REQUIREMENT-*/* ]] || continue
    pkg="${target#requirements/}"
    pkg="${pkg%%/*}"
    printf 'requirements/%s\n' "$pkg"
    return 0
  done
  for peer in "$doc_abs"/requirements/REQUIREMENT-*; do
    [[ -d "$peer" && ! -L "$peer" ]] || continue
    name="${peer##*/}"
    [[ "$name" == *EXAMPLE* ]] && continue
    [[ -f "$peer/index.md" || -f "$peer/README.md" ]] || continue
    printf 'requirements/%s\n' "$name"
    return 0
  done
  return 1
}

# 先查同父目录直接实例，再复用实体映射；命中示例祖先目录时，其下缺失文件一并跳过。
# 调用前已排除目标路径及祖先软链；候选软链和目录内的实体软链另行排除。
existing_instance_for_example() {
  local root="${1%/}" rest="$2" parent="" part stem prefix peer name is_dir instance_rel
  while [[ -n "$rest" ]]; do
    part="${rest%%/*}"
    if [[ "$rest" == */* ]]; then
      rest="${rest#*/}"
      is_dir=1
      stem="$part"
    else
      rest=""
      is_dir=0
      [[ "$part" == *.md ]] || return 1
      stem="${part%.md}"
    fi
    case "$stem" in
      *-EXAMPLE|*-EXAMPLE-*)
        prefix="${stem%%-EXAMPLE*}"
        if [[ -n "$prefix" ]]; then
          for peer in "$root/${parent:+$parent/}${prefix}-"*; do
            name="${peer##*/}"
            [[ "$name" == *EXAMPLE* || -L "$peer" ]] && continue
            if [[ "$is_dir" == 1 ]]; then
              [[ "$name" != "$prefix-" && -d "$peer" && -f "$peer/$name.md" && ! -L "$peer/$name.md" ]] || continue
              printf '%s/%s.md\n' "${peer#"$root/"}" "$name"
            else
              [[ "$name" == *.md && "${name%.md}" != "$prefix-" && -f "$peer" ]] || continue
              printf '%s\n' "${peer#"$root/"}"
            fi
            return 0
          done
          if instance_rel="$(requirement_package_instance_for_example "$parent/${part}")"; then
            printf '%s\n' "$instance_rel"
            return 0
          fi
          if instance_rel="$(example_entity_mapping "$parent/${part}")"; then
            printf '%s\n' "$instance_rel"
            return 0
          fi
        fi
      ;;
    esac
    parent="${parent:+$parent/}$part"
  done
  return 1
}

meta_src_for_local_rel() {
  local src_root="$1" local_rel="$2"
  if [[ "$local_rel" == 'README.md' ]]; then
    if [[ -f "$src_root/README-s.md" ]]; then
      printf '%s' "$src_root/README-s.md"
      return 0
    fi
    if [[ -f "$src_root/README.md" ]]; then
      printf '%s' "$src_root/README.md"
      return 0
    fi
    return 1
  fi
  if [[ -f "$src_root/$local_rel" ]]; then
    printf '%s' "$src_root/$local_rel"
    return 0
  fi
  return 1
}

note_skip_symlink() {
  local rel="$1"
  [[ -n "${SKIP_SYMLINK_SEEN[$rel]:-}" ]] && return 0
  SKIP_SYMLINK_SEEN["$rel"]=1
  SKIP_SYMLINK_LIST+=("$rel")
}

# 软链由独立策略处理；普通文件不能作为父目录，目标叶子须为普通文件。
path_type_conflict() {
  local root="$1" rest="$2" part cur="$1"
  while [[ "$rest" == */* ]]; do
    part="${rest%%/*}"; rest="${rest#*/}"
    cur="$cur/$part"
    [[ ! -e "$cur" || -d "$cur" ]] || return 0
  done
  cur="$cur/$rest"
  [[ -e "$cur" && ! -f "$cur" ]]
}

rel_batch() {
  local rel="$1"
  if [[ "$rel" == */* ]]; then
    printf 'dir:%s' "${rel%%/*}"
  else
    printf 'root'
  fi
}

collect_batches() {
  local rel item pair target batch
  local -A seen=()
  local -a dirs=()
  BATCHES=()
  for rel in \
    "${ADD_LIST[@]+"${ADD_LIST[@]}"}" \
    "${RESTRUCTURE_LIST[@]+"${RESTRUCTURE_LIST[@]}"}" \
    "${OVERWRITE_LIST[@]+"${OVERWRITE_LIST[@]}"}"; do
    batch="$(rel_batch "$rel")"
    [[ -n "${seen[$batch]:-}" ]] && continue
    seen[$batch]=1
  done
  for rel in "${SKIP_LIST[@]+"${SKIP_LIST[@]}"}"; do
    rel="${rel%% *}"
    batch="$(rel_batch "$rel")"
    [[ -n "${seen[$batch]:-}" ]] || seen[$batch]=1
  done
  for pair in "${ENTITY_ALIGN_LIST[@]+"${ENTITY_ALIGN_LIST[@]}"}"; do
    target="${pair#*$'\t'}"
    batch="$(rel_batch "$target")"
    [[ -n "${seen[$batch]:-}" ]] || seen[$batch]=1
  done
  for item in "${ENTITY_BLOCK_LIST[@]+"${ENTITY_BLOCK_LIST[@]}"}"; do
    target="${item#*$'\t'}"
    target="${target%%$'\t'*}"
    batch="$(rel_batch "$target")"
    [[ -n "${seen[$batch]:-}" ]] || seen[$batch]=1
  done
  for pair in \
    "${REQUIREMENT_ALIGN_LIST[@]+"${REQUIREMENT_ALIGN_LIST[@]}"}" \
    "${REQUIREMENT_COMPLIANT_LIST[@]+"${REQUIREMENT_COMPLIANT_LIST[@]}"}"; do
    target="${pair#*$'\t'}"
    batch="$(rel_batch "$target")"
    [[ -n "${seen[$batch]:-}" ]] || seen[$batch]=1
  done
  for item in "${REQUIREMENT_BLOCK_LIST[@]+"${REQUIREMENT_BLOCK_LIST[@]}"}"; do
    target="${item#*$'\t'}"
    target="${target%%$'\t'*}"
    batch="$(rel_batch "$target")"
    [[ -n "${seen[$batch]:-}" ]] || seen[$batch]=1
  done
  [[ -n "${seen[root]:-}" ]] && BATCHES+=(root)
  for batch in "${!seen[@]}"; do
    [[ "$batch" == 'root' ]] || dirs+=("$batch")
  done
  if [[ ${#dirs[@]} -gt 0 ]]; then
    while IFS= read -r batch; do
      [[ -n "$batch" ]] || continue
      BATCHES+=("$batch")
    done < <(printf '%s\n' "${dirs[@]}" | sort)
  fi
  return 0
}

resolve_single_batch() {
  if [[ ${#BATCHES[@]} -eq 0 ]]; then
    printf 'global'
    return 0
  fi
  if [[ ${#BATCHES[@]} -eq 1 ]]; then
    printf '%s' "${BATCHES[0]}"
    return 0
  fi
  error "存在多个内容批次，请用 --batch 显式选择: ${BATCHES[*]}"
}

validate_batch() {
  local batch="$1" item top available='global'
  [[ "$batch" == 'global' ]] && return 0
  [[ "$batch" == 'root' ]] && return 0
  if [[ "$batch" == dir:* ]]; then
    top="${batch#dir:}"
    [[ -n "$top" && "$top" != */* ]] || error "批次格式无效: $batch"
    [[ -d "${META_SRC%/}/$top" || -d "${doc_abs%/}/$top" ]] && return 0
  fi
  for item in "${BATCHES[@]+"${BATCHES[@]}"}"; do
    [[ "$item" == "$batch" ]] && return 0
  done
  [[ ${#BATCHES[@]} -eq 0 ]] || available="${BATCHES[*]} global"
  error "未知批次: $batch（可用: $available）"
}

scan_upgrade_tree() {
  local rel local_rel src_f dst_f instance_rel
  # 本库软链清单（find 不跟随目录软链；另列 -type l）
  while IFS= read -r -d '' rel; do
    rel="${rel#./}"
    [[ -z "$rel" ]] && continue
    if is_legacy_federal_slot_rel "$rel"; then
      note_ignored_legacy_slot_dir "$rel"
      continue
    fi
    note_skip_symlink "$rel"
  done < <(cd "${doc_abs}" && find . -type l -print0)

  while IFS= read -r -d '' rel; do
    rel="${rel#./}"
    [[ -z "$rel" ]] && continue
    if is_legacy_federal_slot_rel "$rel"; then
      note_ignored_legacy_slot_dir "$rel"
      continue
    fi
    local_rel="$rel"
    if [[ "$KNOWLEDGE_TYPE" == application && "$rel" == README-s.md ]]; then
      local_rel=README.md
    elif [[ "$KNOWLEDGE_TYPE" == application && "$rel" == README.md && -f "$META_SRC/README-s.md" ]]; then
      continue
    else
      is_excluded_meta_rel "$rel" && continue
    fi
    version_path_changed "$rel" || continue
    src_f="$META_SRC/$rel"
    dst_f="${doc_abs%/}/$local_rel"

    if path_is_or_under_symlink "${doc_abs%/}" "$local_rel"; then
      note_skip_symlink "$local_rel"
      continue
    fi

    if path_type_conflict "$doc_abs" "$local_rel"; then
      TYPE_CONFLICT_LIST+=("$local_rel")
      continue
    fi
    if [[ ! -e "$dst_f" ]]; then
      if instance_rel="$(existing_instance_for_example "${doc_abs%/}" "$local_rel")"; then
        if [[ "$local_rel" == requirements/REQUIREMENT-EXAMPLE || "$local_rel" == requirements/REQUIREMENT-EXAMPLE/* ]]; then
          SKIP_LIST+=("$local_rel (同类需求包实例已存在: $instance_rel)")
        else
          SKIP_LIST+=("$local_rel (同类实例已存在: $instance_rel)")
        fi
        continue
      fi
      ADD_LIST+=("$local_rel")
      continue
    fi
    if [[ -f "$dst_f" && -f "$src_f" ]]; then
      if files_equal_normalized "$src_f" "$dst_f"; then
        SKIP_LIST+=("$local_rel")
      else
        if is_root_design_rel "$local_rel"; then
          OVERWRITE_LIST+=("$local_rel")
        elif [[ "$local_rel" == *.md ]]; then
          RESTRUCTURE_LIST+=("$local_rel")
        else
          SKIP_LIST+=("$local_rel (非 md 已改·本库胜)")
        fi
      fi
    fi
  done < <(cd "$META_SRC" && find . -type f -print0)

  local -A META_RELS=()
  while IFS= read -r -d '' rel; do
    rel="${rel#./}"
    [[ -z "$rel" ]] && continue
    if is_legacy_federal_slot_rel "$rel"; then
      note_ignored_legacy_slot_dir "$rel"
      continue
    fi
    is_excluded_meta_rel "$rel" && continue
    META_RELS["$rel"]=1
  done < <(cd "$META_SRC" && find . -type f -print0)
  META_RELS['README.md']=1

  while IFS= read -r -d '' rel; do
    rel="${rel#./}"
    [[ -z "$rel" ]] && continue
    [[ "$rel" == 'knowledge-links.yaml' ]] && continue
    if is_legacy_federal_slot_rel "$rel"; then
      note_ignored_legacy_slot_dir "$rel"
      continue
    fi
    if path_is_or_under_symlink "${doc_abs%/}" "$rel"; then
      note_skip_symlink "$rel"
      continue
    fi
    if [[ -z "${META_RELS[$rel]:-}" ]]; then
      LOCAL_ONLY_LIST+=("$rel")
    fi
  done < <(cd "${doc_abs}" && find . -type f -print0)
}

scan_requirement_alignments() {
  local tmp kind sample target reason rc=0
  tmp="$(mktemp "${TMPDIR:-/tmp}/docs-upgrade-requirement-align.XXXXXX")"
  run_python -B "$SCRIPT_DIR/lib/requirement_align.py" \
    --meta-src "$META_SRC" \
    --local-src "$doc_abs" \
    --layer "$KNOWLEDGE_TYPE" >"$tmp" || rc=$?
  if [[ "$rc" -ne 0 ]]; then
    rm -f "$tmp"
    error "需求包样例扫描失败"
  fi
  while IFS=$'\t' read -r kind sample target reason; do
    [[ -n "$kind" ]] || continue
    case "$kind" in
      ALIGN) REQUIREMENT_ALIGN_LIST+=("${sample}"$'\t'"${target}") ;;
      COMPLIANT) REQUIREMENT_COMPLIANT_LIST+=("${sample}"$'\t'"${target}") ;;
      BLOCK) REQUIREMENT_BLOCK_LIST+=("${sample}"$'\t'"${target}"$'\t'"${reason}") ;;
      *) error "需求包样例扫描返回未知动作: $kind" ;;
    esac
  done <"$tmp"
  rm -f "$tmp"
}

scan_entity_alignments() {
  local tmp kind sample entity reason rc=0
  tmp="$(mktemp "${TMPDIR:-/tmp}/docs-upgrade-entity-align.XXXXXX")"
  if [[ "$UPGRADE_MODE" == 'incremental' && -n "$META_GIT_REPO" && -n "$VERSION_FROM_SHA" && -n "$VERSION_TO_SHA" ]]; then
    run_python -B "$SCRIPT_DIR/lib/entity_align.py" \
      --meta-src "$META_SRC" \
      --local-src "$doc_abs" \
      --layer "$KNOWLEDGE_TYPE" \
      --git-repo "$META_GIT_REPO" \
      --git-doc-dir "$META_DOC_DIR" \
      --from-sha "$VERSION_FROM_SHA" \
      --to-sha "$VERSION_TO_SHA" >"$tmp" || rc=$?
  else
    run_python -B "$SCRIPT_DIR/lib/entity_align.py" \
      --meta-src "$META_SRC" \
      --local-src "$doc_abs" \
      --layer "$KNOWLEDGE_TYPE" >"$tmp" || rc=$?
  fi
  if [[ "$rc" -ne 0 ]]; then
    rm -f "$tmp"
    error "实体样例扫描失败"
  fi
  while IFS=$'\t' read -r kind sample entity reason; do
    [[ -n "$kind" ]] || continue
    case "$kind" in
      ALIGN) ENTITY_ALIGN_LIST+=("${sample}"$'\t'"${entity}") ;;
      COMPLIANT) ENTITY_COMPLIANT_LIST+=("${sample}"$'\t'"${entity}") ;;
      BLOCK) ENTITY_BLOCK_LIST+=("${sample}"$'\t'"${entity}"$'\t'"${reason}") ;;
      *) error "实体样例扫描返回未知动作: $kind" ;;
    esac
  done <"$tmp"
  rm -f "$tmp"
}

filter_aligned_local_only() {
  local pair target item
  local -a kept=()
  local -A aligned_targets=()
  for pair in \
    "${ENTITY_ALIGN_LIST[@]+"${ENTITY_ALIGN_LIST[@]}"}" \
    "${ENTITY_COMPLIANT_LIST[@]+"${ENTITY_COMPLIANT_LIST[@]}"}" \
    "${REQUIREMENT_ALIGN_LIST[@]+"${REQUIREMENT_ALIGN_LIST[@]}"}" \
    "${REQUIREMENT_COMPLIANT_LIST[@]+"${REQUIREMENT_COMPLIANT_LIST[@]}"}"; do
    target="${pair#*$'\t'}"
    aligned_targets["$target"]=1
  done
  for item in "${LOCAL_ONLY_LIST[@]+"${LOCAL_ONLY_LIST[@]}"}"; do
    [[ -n "${aligned_targets[$item]:-}" ]] && continue
    kept+=("$item")
  done
  LOCAL_ONLY_LIST=("${kept[@]+"${kept[@]}"}")
}

print_bucket() {
  local title="$1"
  shift
  local -a items=("$@")
  printf '\n== %s (%d) ==\n' "$title" "${#items[@]}"
  local it
  for it in "${items[@]+"${items[@]}"}"; do
    printf ' %s\n' "$it"
  done
}

print_rel_bucket() {
  local title="$1" batch="$2" rel
  shift 2
  local -a items=()
  for rel in "$@"; do
    [[ "$(rel_batch "${rel%% *}")" == "$batch" ]] && items+=("$rel")
  done
  print_bucket "$title" "${items[@]+"${items[@]}"}"
}

print_global_bucket() {
  local -a items=('agent 路径全树改写（幂等兜底）' 'README Agent 注记')
  if [[ "${KNOWLEDGE_TYPE:-}" != 'meta' ]]; then
    items=("DOC_DIR/.agents 软链 -> \$AGENT_ROOT/\$AGENT_DIR" "${items[@]}")
  fi
  print_bucket '全局路径收尾' "${items[@]}"
}

# consumer 内容批：预览 scaffold 后改写集与重填后须跑的第二次 CLI
print_consumer_batch_path_preview() {
  local batch="${1:?}" rel pair sample entity
  local -a scaffold_rels=() second_rels=() items=()
  declare -A seen_scaffold=() seen_second=()

  items+=('DOC_DIR/.agents 软链 -> $AGENT_ROOT/$AGENT_DIR')
  for rel in "${ADD_LIST[@]+"${ADD_LIST[@]}"}" "${OVERWRITE_LIST[@]+"${OVERWRITE_LIST[@]}"}"; do
    [[ "$(rel_batch "$rel")" == "$batch" ]] || continue
    [[ -z "${seen_scaffold[$rel]:-}" ]] || continue
    seen_scaffold[$rel]=1
    scaffold_rels+=("$rel")
    seen_second[$rel]=1
    second_rels+=("$rel")
  done
  for rel in "${RESTRUCTURE_LIST[@]+"${RESTRUCTURE_LIST[@]}"}"; do
    [[ "$(rel_batch "$rel")" == "$batch" ]] || continue
    [[ -z "${seen_second[$rel]:-}" ]] || continue
    seen_second[$rel]=1
    second_rels+=("$rel")
  done
  for pair in \
    "${ENTITY_ALIGN_LIST[@]+"${ENTITY_ALIGN_LIST[@]}"}" \
    "${REQUIREMENT_ALIGN_LIST[@]+"${REQUIREMENT_ALIGN_LIST[@]}"}"; do
    IFS=$'\t' read -r sample entity <<<"$pair"
    [[ -n "$entity" ]] || continue
    [[ "$(rel_batch "$entity")" == "$batch" ]] || continue
    [[ -z "${seen_second[$entity]:-}" ]] || continue
    seen_second[$entity]=1
    second_rels+=("$entity")
  done

  if [[ ${#scaffold_rels[@]} -eq 0 ]]; then
    items+=('scaffold 后路径改写: （本批 ADD/OVERWRITE 为空，跳过改写循环）')
  else
    items+=("scaffold 后路径改写 (${#scaffold_rels[@]}):")
    for rel in "${scaffold_rels[@]}"; do
      items+=("  $rel")
    done
  fi
  items+=('README Agent 注记（幂等）')
  items+=("重填/迁移后须: --rewrite-agent-paths --batch $batch")
  if [[ ${#second_rels[@]} -eq 0 ]]; then
    items+=('第二次路径改写候选: （空）')
  else
    items+=("第二次路径改写候选 (${#second_rels[@]}):")
    for rel in "${second_rels[@]}"; do
      items+=("  $rel")
    done
  fi
  print_bucket 'consumer 路径收尾' "${items[@]}"
}

print_upgrade_plan() {
  info "doc_abs=$doc_abs KNOWLEDGE_TYPE=$KNOWLEDGE_TYPE mode=$UPGRADE_MODE from=${VERSION_FROM:-unversioned} to=${VERSION_TO:-unselected} main_ref=${META_MAIN_REF:-unresolved} revision=${META_REVISION:-unknown} batch=${BATCH_FILTER:-all}"
  print_bucket '忽略遗留槽位' "${IGNORED_SLOT_DIRS[@]+"${IGNORED_SLOT_DIRS[@]}"}"
  print_bucket '跳过软链' "${SKIP_SYMLINK_LIST[@]+"${SKIP_SYMLINK_LIST[@]}"}"
  print_bucket '路径类型冲突' "${TYPE_CONFLICT_LIST[@]+"${TYPE_CONFLICT_LIST[@]}"}"
  if [[ -z "$BATCH_FILTER" ]]; then
    printf '\n== 分批计划 ==\n'
    local batch
    for batch in "${BATCHES[@]+"${BATCHES[@]}"}"; do printf ' %s\n' "$batch"; done
    printf ' global\n'
  fi
  local -a selected=()
  if [[ -n "$BATCH_FILTER" ]]; then
    selected=("$BATCH_FILTER")
  else
    selected=("${BATCHES[@]+"${BATCHES[@]}"}")
    [[ ${#selected[@]} -gt 0 ]] || selected=(root)
    selected+=(global)
  fi
  local selected_batch
  for selected_batch in "${selected[@]}"; do
    printf '\n### 批次 %s\n' "$selected_batch"
    if [[ "$selected_batch" == 'global' ]]; then
      print_global_bucket
      continue
    fi
    print_rel_bucket '新增骨架' "$selected_batch" "${ADD_LIST[@]+"${ADD_LIST[@]}"}"
    print_rel_bucket '跳过' "$selected_batch" "${SKIP_LIST[@]+"${SKIP_LIST[@]}"}"
    print_rel_bucket '结构重填' "$selected_batch" "${RESTRUCTURE_LIST[@]+"${RESTRUCTURE_LIST[@]}"}"
    print_rel_bucket '整文件覆盖' "$selected_batch" "${OVERWRITE_LIST[@]+"${OVERWRITE_LIST[@]}"}"
    print_entity_align_bucket "$selected_batch"
    print_entity_compliant_bucket "$selected_batch"
    print_entity_block_bucket "$selected_batch"
    print_requirement_align_bucket "$selected_batch"
    print_requirement_compliant_bucket "$selected_batch"
    print_requirement_block_bucket "$selected_batch"
    if [[ "${KNOWLEDGE_TYPE:-}" != 'meta' ]]; then
      print_consumer_batch_path_preview "$selected_batch"
    fi
  done
  print_bucket '本库独有(保留)' "${LOCAL_ONLY_LIST[@]+"${LOCAL_ONLY_LIST[@]}"}"
}

print_entity_align_bucket() {
  local batch="${1:-}" pair sample entity
  local -a items=()
  for pair in "${ENTITY_ALIGN_LIST[@]+"${ENTITY_ALIGN_LIST[@]}"}"; do
    IFS=$'\t' read -r sample entity <<<"$pair"
    [[ -z "$batch" || "$(rel_batch "$entity")" == "$batch" ]] && items+=("$sample => $entity")
  done
  print_bucket '实体样例对齐' "${items[@]+"${items[@]}"}"
}

print_entity_compliant_bucket() {
  local batch="${1:-}" pair sample entity
  local -a items=()
  for pair in "${ENTITY_COMPLIANT_LIST[@]+"${ENTITY_COMPLIANT_LIST[@]}"}"; do
    IFS=$'\t' read -r sample entity <<<"$pair"
    [[ -z "$batch" || "$(rel_batch "$entity")" == "$batch" ]] && items+=("$sample => $entity")
  done
  print_bucket '实体样例已合规' "${items[@]+"${items[@]}"}"
}

print_entity_block_bucket() {
  local batch="${1:-}" item sample entity reason
  local -a items=()
  for item in "${ENTITY_BLOCK_LIST[@]+"${ENTITY_BLOCK_LIST[@]}"}"; do
    IFS=$'\t' read -r sample entity reason <<<"$item"
    [[ -z "$batch" || "$(rel_batch "$entity")" == "$batch" ]] && items+=("$sample => $entity ($reason)")
  done
  print_bucket '实体迁移阻断' "${items[@]+"${items[@]}"}"
}

print_requirement_align_bucket() {
  local batch="${1:-}" pair sample target
  local -a items=()
  for pair in "${REQUIREMENT_ALIGN_LIST[@]+"${REQUIREMENT_ALIGN_LIST[@]}"}"; do
    IFS=$'\t' read -r sample target <<<"$pair"
    [[ -z "$batch" || "$(rel_batch "$target")" == "$batch" ]] && items+=("$sample => $target")
  done
  print_bucket '需求包样例对齐' "${items[@]+"${items[@]}"}"
}

print_requirement_compliant_bucket() {
  local batch="${1:-}" pair sample target
  local -a items=()
  for pair in "${REQUIREMENT_COMPLIANT_LIST[@]+"${REQUIREMENT_COMPLIANT_LIST[@]}"}"; do
    IFS=$'\t' read -r sample target <<<"$pair"
    [[ -z "$batch" || "$(rel_batch "$target")" == "$batch" ]] && items+=("$sample => $target")
  done
  print_bucket '需求包样例已合规' "${items[@]+"${items[@]}"}"
}

print_requirement_block_bucket() {
  local batch="${1:-}" item sample target reason
  local -a items=()
  for item in "${REQUIREMENT_BLOCK_LIST[@]+"${REQUIREMENT_BLOCK_LIST[@]}"}"; do
    IFS=$'\t' read -r sample target reason <<<"$item"
    [[ -z "$batch" || "$(rel_batch "$target")" == "$batch" ]] && items+=("$sample => $target ($reason)")
  done
  print_bucket '需求包迁移阻断' "${items[@]+"${items[@]}"}"
}
