#!/usr/bin/env bash
# agent-install.sh — 安装 Agent 资源与 IDE 软链；不写工程 .docsconfig。
set -euo pipefail

readonly SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../../../scripts/lib/bash.sh
source "${SCRIPT_DIR}/../../../scripts/lib/bash.sh"
# shellcheck source=agent-config.sh
source "${SCRIPT_DIR}/agent-config.sh"

declare -A CFG=(
  [repo_root]=""
  [target_abs]=""
  [home_abs]=""
  [store_abs]=""
  [workspace]=""
  [scope]="${DEFAULT_AGENT_SCOPE}"
  [agents_opt]=""
  [dry_run]="0"
  [stamp]=""
)

# scope 展开后的开关（由 agent_scope_apply 填充）
INSTALL_RULES=0
INSTALL_SKILLS=0
INSTALL_HOOKS=0
INSTALL_SCRIPTS=0
INSTALL_KNOWLEDGE=0
INSTALL_CLI=0

declare -a ENABLED_AGENTS=() INSTALL_CATEGORIES=() FROM_PATHS=()
# name -> abs path of CLI package dir (has install.yaml)
declare -A CLI_SOURCES=()
# category/base -> stale managed entry whose IDE links may need cleanup
declare -A PRUNED_AGENT_RESOURCES=()

# shellcheck source=agent-cli.sh
source "${SCRIPT_DIR}/agent-cli.sh"

# 按资源用途排除研发材料；references/README.md 与运行时校验仍须安装。
readonly -a AGENT_DEV_EXCLUDES=(tests evals __pycache__ .pytest_cache .hypothesis .DS_Store '*.pyc' '*.pyo' test-core.sh grader.md)
readonly -a AGENT_INSTALL_EXCLUDES=(README README.md readme.md "${AGENT_DEV_EXCLUDES[@]}")

agent_matches_exclusion() {
  local base="${1:?}" pattern
  shift
  for pattern in "$@"; do
    [[ "$base" == $pattern ]] && return 0
  done
  return 1
}

# 顶层 * 不含隐藏缓存；仅补入已列名的研发材料，不扩大普通资源的同步范围。
append_hidden_development_items() {
  local -n result_items="${1:?}"
  shift
  local root pattern
  for root in "$@"; do
    for pattern in "${AGENT_DEV_EXCLUDES[@]}"; do
      [[ "$pattern" == .* ]] || continue
      if [[ -e "$root/$pattern" || -L "$root/$pattern" ]]; then
        result_items+=("$root/$pattern")
      fi
    done
  done
}

# rsync 与 cp 回退共享同一排除表；更新时移除同步目录内的旧研发材料。
sync_runtime_tree() {
  local src="$1" dst="$2"
  # 安装操作明确授权受管资源更新；局部变量不改变调用方覆盖策略。
  local IO_FORCE=1
  local pattern
  # openrsync 的 **/ 不匹配零层目录，因此首层与嵌套路径分别声明。
  local -a rsync_args=(--delete-excluded --include 'references/README.md' --include '**/references/README.md') find_args=()
  local -a readme_exceptions=(! -path '*/references/README.md')
  # 同步根本身为 references 时，索引相对同步根只有 /README.md。
  if [[ "$src" == */references ]]; then
    rsync_args+=(--include /README.md)
    readme_exceptions+=(! -path "$dst/README.md")
  fi
  # rsync 会物化源根软链；cp 回退也须复制实体，避免过滤绕过或误删源树。
  src="$(cd "$src" && pwd -P)"
  for pattern in "${AGENT_INSTALL_EXCLUDES[@]}"; do
    rsync_args+=(--exclude "$pattern")
    (( ${#find_args[@]} == 0 )) || find_args+=(-o)
    find_args+=(-name "$pattern")
  done
  sync_dir "$src" "$dst" "${rsync_args[@]}"
  if ! dry_run_enabled && ! have_cmd rsync; then
    find "$dst" -depth \( "${find_args[@]}" \) "${readme_exceptions[@]}" -exec rm -rf {} +
  fi
}

remove_installed_development_resource() {
  local path="$1"
  [[ -e "$path" || -L "$path" ]] || return 0
  info "移除旧研发资源：$path"
  run_or_dry rm -rf -- "$path"
}

remove_stale_managed_resource() {
  local path="$1"
  [[ -e "$path" || -L "$path" ]] || return 0
  if dry_run_enabled; then
    log "[dry-run] 移除陈旧资源: $path"
  else
    info "移除陈旧资源：$path"
    rm -rf -- "$path"
  fi
}

agent_install_manifest_root() {
  printf '%s/.agent-install/manifests\n' "$(agent_store_root)"
}

# 稳定短键区分同一分类下的不同安装源，避免多源清单互相覆盖。
agent_install_owner_key() {
  local value="${1:?source path is required}"
  local LC_ALL=C
  local hash=2166136261 i code
  for (( i=0; i<${#value}; i++ )); do
    printf -v code '%d' "'${value:i:1}"
    hash=$(( ((hash ^ code) * 16777619) & 0xffffffff ))
  done
  printf '%08x\n' "$hash"
}

agent_install_manifest_path() {
  local category="$1" owner_key="$2"
  printf '%s/%s/%s.manifest\n' "$(agent_install_manifest_root)" "$category" "$owner_key"
}

agent_install_manifest_entry_valid() {
  local entry="$1"
  [[ -n "$entry" && "$entry" != '.' && "$entry" != '..' && "$entry" != */* ]]
}

agent_install_manifest_read() {
  local file="$1" line
  local -n _manifest_out="${2:?output array is required}"
  _manifest_out=()
  [[ -f "$file" ]] || return 0
  while IFS= read -r line || [[ -n "$line" ]]; do
    [[ -n "$line" && "$line" != '#'* ]] || continue
    agent_install_manifest_entry_valid "$line" || continue
    _manifest_out+=("$line")
  done <"$file"
}

agent_install_manifest_other_claims() {
  local category="$1" owner_key="$2" dir manifest line
  local -n _claims_out="${3:?claims array is required}"
  local _nullglob_was_set=1
  _claims_out=()
  dir="$(agent_install_manifest_root)/$category"
  [[ -d "$dir" ]] || return 0
  nullglob_enable _nullglob_was_set
  local -a manifests=("$dir"/*.manifest)
  for manifest in "${manifests[@]}"; do
    [[ "${manifest##*/}" == "$owner_key.manifest" ]] && continue
    while IFS= read -r line || [[ -n "$line" ]]; do
      [[ -n "$line" && "$line" != '#'* ]] || continue
      agent_install_manifest_entry_valid "$line" || continue
      _claims_out["$line"]=1
    done <"$manifest"
  done
  nullglob_restore _nullglob_was_set
}

agent_install_manifest_write() {
  local category="$1" owner_key="$2" dir file tmp line
  shift 2
  dir="$(agent_install_manifest_root)/$category"
  file="$dir/$owner_key.manifest"
  if dry_run_enabled; then
    log "[dry-run] 更新安装清单: $file"
    return 0
  fi
  ensure_dir "$dir"
  tmp="$file.tmp.$$"
  {
    printf '# agent-install manifest v1\n'
    for line in "$@"; do
      printf '%s\n' "$line"
    done
  } >"$tmp"
  mv -- "$tmp" "$file"
}

agent_install_remove_managed_ide_links() {
  local category="$1" base="$2" source_path="$3" agent link category_link
  for agent in "${ENABLED_AGENTS[@]}"; do
    category_link="$(agent_install_root "$agent")/$category"
    # 整个分类目录已链接到实体树时，删除实体即同步生效。
    [[ -L "$category_link" ]] && continue
    link="$category_link/$base"
    symlink_points_to "$link" "$source_path" || continue
    if dry_run_enabled; then
      log "[dry-run] 移除陈旧 IDE 链接: $link"
    else
      info "移除陈旧 IDE 链接：$link"
      rm -rf -- "$link"
    fi
  done
}

agent_install_prune_category_entry() {
  local category="$1" base="$2" dst_dir="$3"
  local path="$dst_dir/$base"
  PRUNED_AGENT_RESOURCES["$category/$base"]=1
  agent_install_remove_managed_ide_links "$category" "$base" "$path"
  remove_stale_managed_resource "$path"
}

copy_file_plain() {
  IO_DRY_RUN="${CFG[dry_run]:-0}"
  IO_FORCE=1
  IO_BACKUP_FN=''
  export IO_DRY_RUN IO_FORCE IO_BACKUP_FN
  io_copy_file "$1" "$2"
}

agent_store_root() {
  printf '%s\n' "${CFG[store_abs]}"
}

agent_install_root() {
  local agent="$1"
  abs_path "${CFG[target_abs]}/$(get_agent_dir "$agent")"
}

backup_existing_target_path() {
  local p="$1"
  [[ -e "$p" || -L "$p" ]] || return 0

  if [[ -L "$p" ]]; then
    local target_root existing stamp dry_run
    target_root="$(strip_trailing_slash "$(abs_path "${CFG[target_abs]}")")"
    existing="$p"
    stamp="${CFG[stamp]}"
    dry_run="${CFG[dry_run]}"

    local backup_root rel backup_target
    [[ -n "$stamp" ]] || stamp="$(date +%Y-%m-%d_%H-%M-%S)"
    backup_root="${target_root}/.docs-init/${stamp}"
    rel="$(backup_rel_under_root "$target_root" "$existing")"

    backup_target="${backup_root}/${rel}"
    if [[ -e "$backup_target" || -L "$backup_target" ]]; then
      local i=1
      while [[ -e "${backup_target}.__${i}" || -L "${backup_target}.__${i}" ]]; do (( i++ )); done
      backup_target="${backup_target}.__${i}"
    fi

    if [[ "$dry_run" == '1' ]]; then
      printf '信息: [dry-run] 将备份：%s → %s\n' "$existing" "$backup_target" >&2
      return 0
    fi

    mkdir -p "$(dirname "$backup_target")" 2>/dev/null || true
    mv "$existing" "$backup_target"
    printf '信息: 已备份：%s → %s\n' "$existing" "$backup_target" >&2
    return 0
  fi

  docs_backup_path_to_init "${CFG[target_abs]}" "$p" "${CFG[stamp]}" "${CFG[dry_run]}"
}

ensure_symlink() {
  local src="$1" dst="$2"

  # IDE 根或分类目录可能已链接到实体树；不能搬走同一实体再创建自循环链接。
  # 路径比较也覆盖 dry-run 中尚未复制、但父目录已指向同一位置的条目。
  if [[ "$src" -ef "$dst" ]] || [[ "$(abs_path "$src")" == "$(abs_path "$dst")" ]]; then
    return 0
  fi

  if symlink_points_to "$dst" "$src"; then
    return 0
  fi

  if [[ -e "$dst" || -L "$dst" ]]; then
    backup_existing_target_path "$dst"
  fi

  if [[ "${CFG[dry_run]}" == '1' ]]; then
    log "[dry-run] 链接: $dst -> $src"
    return 0
  fi
  ensure_dir "$(dirname "$dst")"
  platform_link_create "$src" "$dst" || error "创建软链失败: $dst"
}

link_store_into_agent_root() {
  local agent="$1" store agent_dir category item base source_dir
  store="$(agent_store_root)"
  agent_dir="$(agent_install_root "$agent")"
  info ">>> 链接 ${agent}：${store} -> ${agent_dir}"
  ensure_dir "$agent_dir"

  local nullglob_was_set=1
  nullglob_enable nullglob_was_set
  for category in "${INSTALL_CATEGORIES[@]}"; do
    case "$category" in
      semantics|layouts|protocols)
        ensure_symlink "$store/$category" "$agent_dir/$category"
        continue
        ;;
    esac
    ensure_dir "$agent_dir/$category"
    source_dir=""
    [[ -n "${CFG[repo_root]}" ]] && source_dir="${CFG[repo_root]}/agent/$category"
    local -A seen=()
    local -a items=()
    # 顶层非元库条目被保留；hooks 整目录同步会删除旧条目。
    if [[ -n "$source_dir" ]]; then
      items+=("$source_dir"/*)
    fi
    if [[ "$category" == hooks ]]; then
      # hooks 整树同步后旧实体可能已消失，仍须识别 IDE 中遗留的研发链接。
      items+=("$agent_dir/$category"/*)
    else
      items+=("$store/$category"/*)
    fi
    if [[ -n "$source_dir" ]]; then
      append_hidden_development_items items "$source_dir" "$store/$category" "$agent_dir/$category"
    else
      append_hidden_development_items items "$store/$category" "$agent_dir/$category"
    fi
    for item in "${items[@]}"; do
      base="${item##*/}"
      if [[ "$item" != */references/README.md ]] && agent_matches_exclusion "$base" "${AGENT_INSTALL_EXCLUDES[@]}"; then
        # 仅清理此前指向本实体树的研发链接，保留 IDE 自有文件及其他链接。
        if [[ "$category" == hooks || -z "$source_dir" || -e "$source_dir/$base" || -L "$source_dir/$base" ]] \
          && agent_matches_exclusion "$base" "${AGENT_DEV_EXCLUDES[@]}" \
          && symlink_points_to "$agent_dir/$category/$base" "$store/$category/$base"; then
          remove_installed_development_resource "$agent_dir/$category/$base"
        fi
        continue
      fi
      if [[ "$category" == hooks ]]; then
        [[ -n "$source_dir" && ( -e "$source_dir/$base" || -L "$source_dir/$base" ) ]] || continue
      fi
      [[ -n "${seen[$base]:-}" ]] && continue
      seen[$base]=1
      ensure_symlink "$store/$category/$base" "$agent_dir/$category/$base"
    done
    local stale key
    for key in "${!PRUNED_AGENT_RESOURCES[@]}"; do
      [[ "$key" == "$category/"* ]] || continue
      base="${key#*/}"
      # 同一轮另一安装源可能重新提供该项。
      [[ -e "$store/$category/$base" || -L "$store/$category/$base" ]] && continue
      stale="$agent_dir/$category/$base"
      symlink_points_to "$stale" "$store/$category/$base" || continue
      if dry_run_enabled; then
        log "[dry-run] 移除陈旧 IDE 链接: $stale"
      else
        info "移除陈旧 IDE 链接：$stale"
        rm -rf -- "$stale"
      fi
    done
  done
  if (( INSTALL_HOOKS == 1 )) && [[ -n "${CFG[repo_root]}" ]] && [[ -f "${CFG[repo_root]}/agent/hooks.json" ]]; then
    ensure_symlink "$store/hooks.json" "$agent_dir/hooks.json"
  fi
  nullglob_restore nullglob_was_set
}

install_agent_resource_from() {
  local label="$1" src_root="$2" dst_rel="$3"
  local item base dst_dir owner_key manifest_file
  local -a items=() previous=() current=()
  local -A seen=() current_set=() other_claims=()

  dst_dir="$(agent_store_root)/${dst_rel}"
  info ">>> 安装：${label}"
  ensure_dir "$dst_dir"
  info "  同步 ${label}：${src_root} → ${dst_dir}"

  owner_key="$(agent_install_owner_key "$src_root")"
  manifest_file="$(agent_install_manifest_path "$dst_rel" "$owner_key")"
  agent_install_manifest_read "$manifest_file" previous
  agent_install_manifest_other_claims "$dst_rel" "$owner_key" other_claims

  local _nullglob_was_set=1
  nullglob_enable _nullglob_was_set
  items=("$src_root"/*)
  append_hidden_development_items items "$src_root"
  for item in "${items[@]}"; do
    base="${item##*/}"
    [[ -n "${seen[$base]:-}" ]] && continue
    seen[$base]=1
    current+=("$base")
    current_set[$base]=1

    if [[ "$item" != */references/README.md ]] && agent_matches_exclusion "$base" "${AGENT_INSTALL_EXCLUDES[@]}"; then
      if agent_matches_exclusion "$base" "${AGENT_DEV_EXCLUDES[@]}"; then
        remove_installed_development_resource "$dst_dir/$base"
      else
        # 顶层 README 等过滤项可能由旧版安装器遗留，按源端当前状态清理。
        agent_install_prune_category_entry "$dst_rel" "$base" "$dst_dir"
      fi
      continue
    fi

    if [[ -d "$item" ]]; then
      sync_runtime_tree "$item" "$dst_dir/$base"
    else
      copy_file_plain "$item" "$dst_dir/$base"
    fi
  done
  nullglob_restore _nullglob_was_set

  # 只删除同一安装源上次管理、当前已消失的顶层项；本地/第三方新增项无清单记录，保留。
  for base in "${previous[@]}"; do
    [[ -n "${current_set[$base]:-}" ]] && continue
    [[ -n "${other_claims[$base]:-}" ]] && continue
    agent_install_prune_category_entry "$dst_rel" "$base" "$dst_dir"
  done
  agent_install_manifest_write "$dst_rel" "$owner_key" "${current[@]}"
}

install_agent_resource() {
  local label="$1" src_rel="$2" dst_rel="$3"
  install_agent_resource_from "$label" "${CFG[repo_root]}/${src_rel}" "$dst_rel"
}

# 分类名集合：rules|skills|hooks|scripts|semantics|layouts|protocols|cli（knowledge|references 为兼容别名）
agent_install_is_category_name() {
  case "$1" in
    rules|skills|hooks|scripts|semantics|layouts|protocols|knowledge|references|cli) return 0 ;;
    *) return 1 ;;
  esac
}

agent_install_is_cli_package_dir() {
  local path="$1"
  [[ -d "$path" && -f "$path/install.yaml" && -f "$path/pyproject.toml" ]]
}

# 解析 --from：输出 kind 与绝对路径。
# kind=meta|agent|category|cli|cli_bundle|skill|skills_bundle
agent_install_classify_from() {
  local raw="$1"
  local path base child hits=0
  path="$(strip_trailing_slash "$(abs_path "$raw")")"
  [[ -d "$path" ]] || error "--from 不是目录: $raw"
  if [[ -d "$path/agent" ]]; then
    printf '%s\t%s\n' meta "$path"
    return 0
  fi
  base="${path##*/}"
  if agent_install_is_category_name "$base"; then
    printf '%s\t%s\n' category "$path"
    return 0
  fi
  if agent_install_is_cli_package_dir "$path"; then
    printf '%s\t%s\n' cli "$path"
    return 0
  fi
  if [[ -f "$path/SKILL.md" ]]; then
    printf '%s\t%s\n' skill "$path"
    return 0
  fi
  for child in rules skills hooks scripts semantics layouts protocols knowledge references cli; do
    [[ -d "$path/$child" ]] && hits=$((hits + 1))
  done
  if [[ "$base" == agent ]] || (( hits >= 2 )); then
    printf '%s\t%s\n' agent "$path"
    return 0
  fi
  local _nullglob_was_set=1 skill_hits=0 cli_hits=0
  nullglob_enable _nullglob_was_set
  for child in "$path"/*; do
    [[ -d "$child" && -f "$child/SKILL.md" ]] && skill_hits=$((skill_hits + 1))
    agent_install_is_cli_package_dir "$child" && cli_hits=$((cli_hits + 1))
  done
  nullglob_restore _nullglob_was_set
  if (( cli_hits > 0 )); then
    printf '%s\t%s\n' cli_bundle "$path"
    return 0
  fi
  if (( skill_hits > 0 )); then
    printf '%s\t%s\n' skills_bundle "$path"
    return 0
  fi
  error "--from 无法识别（需元库根、agent/ 树、分类目录、CLI 包、技能根或父目录）: $raw"
}

agent_install_category_selected() {
  local want="$1" category
  for category in "${INSTALL_CATEGORIES[@]}"; do
    [[ "$category" == "$want" ]] && return 0
  done
  return 1
}

agent_install_install_agent_tree() {
  local agent_root="$1" label="$2" category
  for category in "${INSTALL_CATEGORIES[@]}"; do
    [[ -d "$agent_root/$category" ]] || continue
    if [[ "$category" == hooks ]]; then
      info ">>> 安装外部 hooks ($label)"
      sync_runtime_tree "$agent_root/hooks" "$(agent_store_root)/hooks"
    else
      install_agent_resource_from "$category ($label)" "$agent_root/$category" "$category"
    fi
  done
  if (( INSTALL_HOOKS == 1 )) && [[ -f "$agent_root/hooks.json" ]]; then
    copy_file_plain "$agent_root/hooks.json" "$(agent_store_root)/hooks.json"
  fi
}

agent_install_register_cli() {
  local dir="$1" name
  agent_install_is_cli_package_dir "$dir" || return 1
  name="${dir##*/}"
  if [[ -n "${CLI_SOURCES[$name]:-}" && "${CLI_SOURCES[$name]}" != "$dir" ]]; then
    warn "CLI $name 多源，沿用 ${CLI_SOURCES[$name]}（忽略 $dir）"
    return 0
  fi
  CLI_SOURCES[$name]="$dir"
}

agent_install_register_cli_tree() {
  local root="$1" child
  [[ -d "$root" ]] || return 0
  local _nullglob_was_set=1
  nullglob_enable _nullglob_was_set
  for child in "$root"/*; do
    agent_install_register_cli "$child" || true
  done
  nullglob_restore _nullglob_was_set
}

# 从 SKILL.md frontmatter 提取 cli: 列表（支持块序列与 [a, b]）。
agent_install_skill_cli_deps() {
  local skill_md="$1"
  [[ -f "$skill_md" ]] || return 0
  awk '
    BEGIN { in_fm=0; in_cli=0 }
    NR==1 && $0=="---" { in_fm=1; next }
    in_fm && $0=="---" { exit }
    !in_fm { next }
    /^cli:[[:space:]]*\[/ {
      line=$0
      sub(/^cli:[[:space:]]*\[/, "", line)
      sub(/\].*$/, "", line)
      n=split(line, parts, /,/)
      for (i=1;i<=n;i++) {
        gsub(/^[[:space:]]+|[[:space:]]+$/, "", parts[i])
        gsub(/^["'\'']+|["'\'']+$/, "", parts[i])
        if (parts[i] != "") print parts[i]
      }
      in_cli=0
      next
    }
    /^cli:[[:space:]]*$/ { in_cli=1; next }
    in_cli && /^[[:space:]]*-[[:space:]]+/ {
      line=$0
      sub(/^[[:space:]]*-[[:space:]]+/, "", line)
      gsub(/^["'\'']+|["'\'']+$/, "", line)
      if (line != "") print line
      next
    }
    in_cli && /^[^[:space:]]/ { in_cli=0 }
  ' "$skill_md"
}

# 解析 install.yaml 的 packages: 列表 → 绝对路径（相对 CLI 包目录）。
agent_install_cli_package_paths() {
  local cli_dir="$1" yaml="$1/install.yaml" line in_packages=0 rel abs
  [[ -f "$yaml" ]] || error "缺少 install.yaml: $yaml"
  while IFS= read -r line || [[ -n "$line" ]]; do
    [[ "$line" =~ ^[[:space:]]*# ]] && continue
    if [[ "$line" =~ ^packages:[[:space:]]*$ ]]; then
      in_packages=1
      continue
    fi
    if (( in_packages == 1 )); then
      if [[ "$line" =~ ^[^[:space:]] ]]; then
        break
      fi
      if [[ "$line" =~ ^[[:space:]]+-[[:space:]]+(.+)$ ]]; then
        rel="${BASH_REMATCH[1]}"
        rel="${rel%\"}" ; rel="${rel#\"}"
        rel="${rel%\'}" ; rel="${rel#\'}"
        if [[ "$rel" == . ]]; then
          abs="$cli_dir"
        else
          abs="$(strip_trailing_slash "$(abs_path "$cli_dir/$rel")")"
        fi
        [[ -d "$abs" ]] || error "CLI 依赖包不存在: $rel（相对 $cli_dir）"
        printf '%s\n' "$abs"
      fi
    fi
  done <"$yaml"
}

agent_install_resolve_cli_name() {
  local name="$1" candidate skill_dir="${2:-}"
  if [[ -n "${CLI_SOURCES[$name]:-}" ]]; then
    printf '%s\n' "${CLI_SOURCES[$name]}"
    return 0
  fi
  if [[ -n "$skill_dir" ]]; then
    candidate="$(abs_path "$skill_dir/../../cli/$name" 2>/dev/null || true)"
    if agent_install_is_cli_package_dir "${candidate:-}"; then
      printf '%s\n' "$candidate"
      return 0
    fi
  fi
  if [[ -n "${CFG[repo_root]}" ]]; then
    candidate="${CFG[repo_root]}/agent/cli/$name"
    if agent_install_is_cli_package_dir "$candidate"; then
      printf '%s\n' "$candidate"
      return 0
    fi
  fi
  local raw kind path
  for raw in "${FROM_PATHS[@]+"${FROM_PATHS[@]}"}"; do
    [[ -n "$raw" ]] || continue
    path="$(strip_trailing_slash "$(abs_path "$raw")")"
    if [[ -d "$path/agent/cli/$name" ]] && agent_install_is_cli_package_dir "$path/agent/cli/$name"; then
      printf '%s\n' "$path/agent/cli/$name"
      return 0
    fi
    if [[ -d "$path/cli/$name" ]] && agent_install_is_cli_package_dir "$path/cli/$name"; then
      printf '%s\n' "$path/cli/$name"
      return 0
    fi
    if [[ "${path##*/}" == "$name" ]] && agent_install_is_cli_package_dir "$path"; then
      printf '%s\n' "$path"
      return 0
    fi
  done
  return 1
}

agent_install_venv_python() {
  # 测试可注入 AGENT_INSTALL_PYTHON；否则走共享 Python 3 探测（python3 再 python，跨平台）。
  if [[ -n "${AGENT_INSTALL_PYTHON:-}" ]]; then
    printf '%s\n' "$AGENT_INSTALL_PYTHON"
    return 0
  fi
  resolve_python3
}

# venv 内解释器相对路径：POSIX 为 bin/python，Windows 为 Scripts/python.exe。
# 可注入 AGENT_INSTALL_VENV_PY_REL 便于测试。
agent_install_venv_py_rel() {
  if [[ -n "${AGENT_INSTALL_VENV_PY_REL:-}" ]]; then
    printf '%s\n' "${AGENT_INSTALL_VENV_PY_REL}"
  elif is_windows_platform; then
    printf 'Scripts/python.exe\n'
  else
    printf 'bin/python\n'
  fi
}

agent_install_one_cli() {
  local name="$1" cli_dir="$2" agent agent_root venv_dir py py_rel venv_py pkg
  local -a pkgs=()
  while IFS= read -r pkg; do
    [[ -n "$pkg" ]] && pkgs+=("$pkg")
  done < <(agent_install_cli_package_paths "$cli_dir")
  (( ${#pkgs[@]} > 0 )) || error "CLI $name 的 install.yaml 未声明 packages"

  py="$(agent_install_venv_python)"
  command -v "$py" >/dev/null 2>&1 || error "未找到 Python：$py（安装 CLI 需要）"
  py_rel="$(agent_install_venv_py_rel)"

  for agent in "${ENABLED_AGENTS[@]}"; do
    agent_root="$(agent_install_root "$agent")"
    venv_dir="$agent_root/cli/$name"
    venv_py="$venv_dir/$py_rel"
    info ">>> 安装 CLI：$name → $venv_dir"
    if [[ "${CFG[dry_run]}" == 1 ]]; then
      info "  [dry-run] $py -m venv $venv_dir"
      info "  [dry-run] $venv_py -m pip install ${pkgs[*]}"
      continue
    fi
    if [[ ! -x "$venv_py" ]]; then
      ensure_dir "$(dirname "$venv_dir")"
      "$py" -m venv "$venv_dir"
    fi
    "$venv_py" -m pip install --upgrade pip >/dev/null
    "$venv_py" -m pip install "${pkgs[@]}"
  done
}

agent_install_collect_skill_cli_deps() {
  local skill_dir dep cli_dir
  for skill_dir in "$@"; do
    [[ -f "$skill_dir/SKILL.md" ]] || continue
    while IFS= read -r dep; do
      [[ -n "$dep" ]] || continue
      if cli_dir="$(agent_install_resolve_cli_name "$dep" "$skill_dir")"; then
        agent_install_register_cli "$cli_dir" || true
        CLI_SOURCES[$dep]="$cli_dir"
      else
        error "技能 ${skill_dir##*/} 依赖 CLI $dep，但未找到含 install.yaml 的包"
      fi
    done < <(agent_install_skill_cli_deps "$skill_dir/SKILL.md")
  done
}

agent_install_install_skill_dirs() {
  local skill_dir name dst
  local -a synced=()
  ensure_dir "$(agent_store_root)/skills"
  for skill_dir in "$@"; do
    [[ -n "$skill_dir" ]] || continue
    name="${skill_dir##*/}"
    dst="$(agent_store_root)/skills/$name"
    info ">>> 安装外部技能：$name"
    info "  同步 skills：$skill_dir → $dst"
    sync_runtime_tree "$skill_dir" "$dst"
    synced+=("$skill_dir")
  done
  agent_install_collect_skill_cli_deps "${synced[@]}"
}

agent_install_install_cli_dirs() {
  local cli_dir
  for cli_dir in "$@"; do
    agent_install_register_cli "$cli_dir" \
      || error "不是 CLI 包（需 install.yaml + pyproject.toml）: $cli_dir"
  done
}

agent_install_flush_clis() {
  local name
  (( ${#CLI_SOURCES[@]} > 0 )) || return 0
  for name in "${!CLI_SOURCES[@]}"; do
    agent_install_one_cli "$name" "${CLI_SOURCES[$name]}"
  done
}

agent_install_install_from_paths() {
  local raw kind path base child
  local -a skill_dirs=() cli_dirs=()
  (( ${#FROM_PATHS[@]} > 0 )) || return 0
  for raw in "${FROM_PATHS[@]}"; do
    IFS=$'\t' read -r kind path < <(agent_install_classify_from "$raw")
    case "$kind" in
      meta)
        agent_install_install_agent_tree "$path/agent" "from:$raw"
        if (( INSTALL_CLI == 1 )); then
          agent_install_register_cli_tree "$path/agent/cli"
        fi
        if (( INSTALL_SKILLS == 1 )) && [[ -d "$path/agent/skills" ]]; then
          skill_dirs=()
          local _ng=1
          nullglob_enable _ng
          for child in "$path/agent/skills"/*; do
            [[ -d "$child" && -f "$child/SKILL.md" ]] && skill_dirs+=("$child")
          done
          nullglob_restore _ng
          agent_install_collect_skill_cli_deps "${skill_dirs[@]}"
        fi
        ;;
      agent)
        agent_install_install_agent_tree "$path" "from:$raw"
        if (( INSTALL_CLI == 1 )); then
          agent_install_register_cli_tree "$path/cli"
        fi
        if (( INSTALL_SKILLS == 1 )) && [[ -d "$path/skills" ]]; then
          skill_dirs=()
          local _ng2=1
          nullglob_enable _ng2
          for child in "$path/skills"/*; do
            [[ -d "$child" && -f "$child/SKILL.md" ]] && skill_dirs+=("$child")
          done
          nullglob_restore _ng2
          agent_install_collect_skill_cli_deps "${skill_dirs[@]}"
        fi
        ;;
      category)
        base="${path##*/}"
        if [[ "$base" == cli ]]; then
          (( INSTALL_CLI == 1 )) || error "--from cli/ 需要 --scope 含 cli（例如 --scope=c 或 a）: $raw"
          agent_install_register_cli_tree "$path"
        else
          agent_install_category_selected "$base" \
            || error "--from 分类 $base 不在当前 scope（${CFG[scope]}）内: $raw"
          if [[ "$base" == hooks ]]; then
            info ">>> 安装外部 hooks (from:$raw)"
            sync_runtime_tree "$path" "$(agent_store_root)/hooks"
            [[ -f "$path/../hooks.json" ]] && copy_file_plain "$(abs_path "$path/../hooks.json")" "$(agent_store_root)/hooks.json"
          else
            install_agent_resource_from "$base (from:$raw)" "$path" "$base"
          fi
          if [[ "$base" == skills ]]; then
            skill_dirs=()
            local _ng3=1
            nullglob_enable _ng3
            for child in "$path"/*; do
              [[ -d "$child" && -f "$child/SKILL.md" ]] && skill_dirs+=("$child")
            done
            nullglob_restore _ng3
            agent_install_collect_skill_cli_deps "${skill_dirs[@]}"
          fi
        fi
        ;;
      cli)
        (( INSTALL_CLI == 1 )) \
          || error "--from CLI 包需要 --scope 含 cli（例如 --scope=c 或 a）: $raw"
        agent_install_install_cli_dirs "$path"
        ;;
      cli_bundle)
        (( INSTALL_CLI == 1 )) || error "--from CLI 父目录需要 --scope 含 cli（例如 --scope=c）: $raw"
        agent_install_register_cli_tree "$path"
        ;;
      skill)
        agent_install_category_selected skills \
          || error "--from 技能路径需要 --scope 包含 skills: $raw"
        agent_install_install_skill_dirs "$path"
        ;;
      skills_bundle)
        agent_install_category_selected skills \
          || error "--from 技能父目录需要 --scope 包含 skills: $raw"
        skill_dirs=()
        local _nullglob_was_set=1
        nullglob_enable _nullglob_was_set
        for child in "$path"/*; do
          [[ -d "$child" && -f "$child/SKILL.md" ]] && skill_dirs+=("$child")
        done
        nullglob_restore _nullglob_was_set
        agent_install_install_skill_dirs "${skill_dirs[@]}"
        ;;
      *)
        error "--from 内部分类失败: $kind"
        ;;
    esac
  done
}

agent_install_install() {
  local category child
  local -a skill_dirs=()
  if [[ -n "${CFG[repo_root]}" ]]; then
    for category in "${INSTALL_CATEGORIES[@]}"; do
      if [[ "$category" == hooks ]]; then
        sync_runtime_tree "${CFG[repo_root]}/agent/hooks" "$(agent_store_root)/hooks"
      else
        install_agent_resource "$category" "agent/$category" "$category"
      fi
    done
    if (( INSTALL_HOOKS == 1 )) && [[ -f "${CFG[repo_root]}/agent/hooks.json" ]]; then
      copy_file_plain "${CFG[repo_root]}/agent/hooks.json" "$(agent_store_root)/hooks.json"
    fi
    if (( INSTALL_CLI == 1 )); then
      agent_install_register_cli_tree "${CFG[repo_root]}/agent/cli"
    fi
    if (( INSTALL_SKILLS == 1 )) && [[ -d "${CFG[repo_root]}/agent/skills" ]]; then
      local _ng=1
      nullglob_enable _ng
      for child in "${CFG[repo_root]}/agent/skills"/*; do
        [[ -d "$child" && -f "$child/SKILL.md" ]] && skill_dirs+=("$child")
      done
      nullglob_restore _ng
      agent_install_collect_skill_cli_deps "${skill_dirs[@]}"
    fi
  fi
  agent_install_install_from_paths
  agent_install_flush_clis
  local agent
  for agent in "${ENABLED_AGENTS[@]}"; do
    link_store_into_agent_root "$agent"
  done
}

agent_install_main() {
  agent_install_parse_args "$@"
  # 共享库也读这两个变量；预览与实跑统一以本次 CLI 为准。
  DRY_RUN="${CFG[dry_run]}"
  IO_DRY_RUN="${CFG[dry_run]}"
  agent_install_prepare
  info "安装过滤：排除 ${AGENT_INSTALL_EXCLUDES[*]}；references/README.md 例外，保留运行时校验脚本。同步范围内旧研发资源与同一源陈旧类别根项会清理（.DS_Store）。"
  ensure_dir "$(agent_store_root)"
  docsconfig_write_workspace "$(agent_store_root)" "${CFG[workspace]}" "${CFG[dry_run]}"
  agent_install_install
  if [[ "${CFG[dry_run]}" == 1 ]]; then
    info "预览完成：agent-install（未写入）"
  else
    info "完成：agent-install"
  fi
}

agent_install_main "$@"
