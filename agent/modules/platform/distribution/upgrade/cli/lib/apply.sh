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
# 兼容直接加载旧函数的调用方，拒绝发生在备份和路径处理之前。
_reject_library_write() {
  echo "[ERROR] 旧知识库升级仅支持预览，请改用 kb-upgrade" >&2
  return 2
}

backup_file_to_stamp() { _reject_library_write; }
ensure_backup_root() { _reject_library_write; }
backup_existing_targets() { _reject_library_write; }
apply_scaffold() { _reject_library_write; }
finish_batch() { _reject_library_write; }
ensure_consumer_agents_symlink() { _reject_library_write; }
rewrite_agent_paths_for_rels() { _reject_library_write; }
inject_consumer_readme_note() { _reject_library_write; }
finish_consumer_batch_paths() { _reject_library_write; }
run_rewrite_agent_paths() { _reject_library_write; }
finish_global() { _reject_library_write; }

# 包文件先进入临时副本，摘要与计划一致后才替换目标。锁是目标旁的 manifest.lock。
# DOCS_UPGRADE_INJECT=copy|second-write|lock 在复制、第二包写入、锁更新处失败并恢复。
apply_package_switch() {
  local target="${1:?target}" plan="${2:?plan}"
  local stage backup status
  stage="$(mktemp -d "${TMPDIR:-/tmp}/docs-upgrade-stage.XXXXXX")"
  backup="$(mktemp -d "${TMPDIR:-/tmp}/docs-upgrade-backup.XXXXXX")"
  # || 左侧会关掉函数体内的 set -e。子 shell 打开 set -e，外层 set +e 后再读 $?。
  set +e
  (
    set -euo pipefail
    _apply_package_switch_body "$target" "$plan" "$stage" "$backup"
  )
  status=$?
  set -e
  rm -rf "$stage"
  if [[ -f "$backup/conflict" ]]; then
    printf '保留升级备份: %s\n' "$backup" >&2
  else
    rm -rf "$backup"
  fi
  return "$status"
}

_apply_package_switch_body() {
  set -euo pipefail
  local target="$1" plan="$2" stage="$3" backup="$4"
  local order="$plan/order" new_lock="$plan/manifest.lock"
  local -a rels=() digests=()
  local rel digest i source actual expected
  [[ -f "$order" && -f "$new_lock" ]] || { printf '%s\n' '缺少切换计划' >&2; return 1; }
  while IFS=$'\t' read -r rel digest || [[ -n "${rel:-}" ]]; do
    [[ -n "${rel:-}" ]] || continue
    case "$rel" in
      /*|../*|*/../*|*/..)
        printf '%s\n' "拒绝路径: $rel" >&2
        return 1
        ;;
    esac
    rels+=("$rel")
    digests+=("$digest")
  done <"$order"
  [[ ${#rels[@]} -gt 0 ]] || { printf '%s\n' '切换计划为空' >&2; return 1; }

  for i in "${!rels[@]}"; do
    rel="${rels[$i]}"
    source="$plan/files/$rel"
    [[ -f "$source" ]] || { printf '%s\n' "缺少包文件: $rel" >&2; return 1; }
    if [[ "${DOCS_UPGRADE_INJECT:-}" == copy ]]; then
      printf '%s\n' '复制失败，未替换目标' >&2
      return 1
    fi
    mkdir -p "$stage/$(dirname "$rel")"
    cp "$source" "$stage/$rel" || { printf '%s\n' "复制失败: $rel" >&2; return 1; }
    actual="$(_upgrade_sha256 "$stage/$rel")"
    expected="$(printf '%s' "${digests[$i]}" | tr '[:upper:]' '[:lower:]')"
    if [[ "$actual" != "$expected" ]]; then
      printf '%s\n' "摘要不一致: $rel" >&2
      return 1
    fi
  done

  : >"$backup/existed.txt"
  : >"$backup/created.txt"
  : >"$backup/rels.txt"
  mkdir "$backup/written"
  if [[ -f "$target/manifest.lock" ]]; then
    printf '%s\n' 'manifest.lock' >>"$backup/existed.txt"
    if ! cp "$target/manifest.lock" "$backup/manifest.lock"; then
      printf '%s\n' '锁备份失败，未写入目标' >&2
      return 1
    fi
  fi
  for rel in "${rels[@]}"; do
    mkdir -p "$backup/written/$(dirname "$rel")"
    if [[ -f "$target/$rel" ]]; then
      printf '%s\n' "$rel" >>"$backup/existed.txt"
      mkdir -p "$backup/files/$(dirname "$rel")"
      if ! cp "$target/$rel" "$backup/files/$rel"; then
        printf '%s\n' "备份失败，未写入目标: $rel" >&2
        return 1
      fi
    fi
  done

  for i in "${!rels[@]}"; do
    if [[ "${DOCS_UPGRADE_INJECT:-}" == second-write && "$i" -eq 1 ]]; then
      _apply_package_restore "$target" "$backup"
      printf '%s\n' '第二包写入失败' >&2
      return 1
    fi
    rel="${rels[$i]}"
    if [[ ! -e "$target/$rel" ]]; then
      printf '%s\n' "$rel" >>"$backup/created.txt"
    fi
    mkdir -p "$target/$(dirname "$rel")"
    if ! cp "$stage/$rel" "$target/$rel"; then
      _apply_package_restore "$target" "$backup" || true
      printf '%s\n' "写入失败: $rel" >&2
      return 1
    fi
    printf '%s\n' "${digests[$i],,}" >"$backup/written/$rel"
    printf '%s\n' "$rel" >>"$backup/rels.txt"
  done

  if [[ "${DOCS_UPGRADE_INJECT:-}" == lock ]]; then
    _apply_package_restore "$target" "$backup"
    printf '%s\n' '锁更新失败' >&2
    return 1
  fi

  if [[ ! -e "$target/manifest.lock" ]]; then
    printf '%s\n' 'manifest.lock' >>"$backup/created.txt"
  fi
  if ! cp "$new_lock" "$target/manifest.lock"; then
    _apply_package_restore "$target" "$backup" || true
    printf '%s\n' '锁更新失败' >&2
    return 1
  fi
  _upgrade_sha256 "$new_lock" >"$backup/written/manifest.lock"
  if [[ "${DOCS_UPGRADE_INJECT:-}" == ownership || "${DOCS_UPGRADE_INJECT:-}" == discovery ]]; then
    _apply_package_restore "$target" "$backup" || true
    printf '%s\n' '归属/发现入口更新失败' >&2
    return 1
  fi
}

_upgrade_can_restore() {
  local path="$1/$3" backup="$2" rel="$3" digest
  [[ -d "$backup/written" ]] || return 0  # 旧格式备份
  if [[ -f "$path" && ! -L "$path" ]] && digest="$(_upgrade_sha256 "$path")" &&
      [[ "$digest" == "$(<"$backup/written/$rel")" ]]; then
    return 0
  fi
  printf '恢复冲突，保留外部改动: %s\n' "$rel" >&2
  : >"$backup/conflict"
  return 1
}

_apply_package_restore() {
  set -euo pipefail
  local target="$1" backup="$2" rel missing=0
  [[ -f "$backup/rels.txt" ]] || return 0
  while IFS= read -r rel || [[ -n "${rel:-}" ]]; do
    [[ -n "${rel:-}" ]] || continue
    _upgrade_can_restore "$target" "$backup" "$rel" || { missing=1; continue; }
    if [[ -f "$backup/files/$rel" ]]; then
      mkdir -p "$(dirname "$target/$rel")"
      cp "$backup/files/$rel" "$target/$rel"
    elif _upgrade_listed "$backup/created.txt" "$rel"; then
      rm -f "$target/$rel"
    elif _upgrade_listed "$backup/existed.txt" "$rel"; then
      printf '%s\n' "备份缺失，保留原文件: $rel" >&2
      missing=1
    fi
  done <"$backup/rels.txt"
  if [[ -d "$backup/written" ]]; then
    if [[ ! -f "$backup/written/manifest.lock" ]]; then
      return "$missing"
    fi
    _upgrade_can_restore "$target" "$backup" manifest.lock || return 1
  fi
  if [[ -f "$backup/manifest.lock" ]]; then
    cp "$backup/manifest.lock" "$target/manifest.lock"
  elif _upgrade_listed "$backup/created.txt" 'manifest.lock'; then
    rm -f "$target/manifest.lock"
  elif _upgrade_listed "$backup/existed.txt" 'manifest.lock'; then
    printf '%s\n' '锁备份缺失，保留原锁' >&2
    missing=1
  fi
  [[ "$missing" -eq 0 ]]
}

_upgrade_listed() {
  local file="$1" needle="$2" line
  [[ -f "$file" ]] || return 1
  while IFS= read -r line || [[ -n "${line:-}" ]]; do
    [[ "$line" == "$needle" ]] && return 0
  done <"$file"
  return 1
}

_upgrade_sha256() {
  "$(resolve_python3)" -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$1"
}
