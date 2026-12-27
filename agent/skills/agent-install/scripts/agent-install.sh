#!/usr/bin/env bash
# agent-install.sh — 安装 Agent 资源与 IDE 软链；不写工程 .docsconfig。
set -euo pipefail

readonly SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_AGENT_HOME="$(cd "${SCRIPT_DIR}/../../.." && pwd)"
if [[ -f "$_AGENT_HOME/modules/core/foundation/scripts/lib/bash.sh" ]]; then
  # shellcheck disable=SC1090
  source "$_AGENT_HOME/modules/core/foundation/scripts/lib/bash.sh"
elif [[ -f "$_AGENT_HOME/scripts/lib/bash.sh" ]]; then
  # shellcheck disable=SC1090
  source "$_AGENT_HOME/scripts/lib/bash.sh"
else
  echo "[ERROR] missing lib/bash.sh under $_AGENT_HOME" >&2
  exit 1
fi
# shellcheck source=agent-config.sh
source "${SCRIPT_DIR}/agent-config.sh"

declare -A CFG=(
  [repo_root]=""
  [target_abs]=""
  [home_abs]=""
  [store_abs]=""
  [workspace]=""
  [packages]=""
  [packages_file]=""
  [lock]=""
  [scope]="${DEFAULT_AGENT_SCOPE}"
  [agents_opt]=""
  [dry_run]="0"
  [stamp]=""
)

# scope 展开后的开关（由 agent_scope_apply 填充）
INSTALL_RULES=0
INSTALL_SKILLS=0
INSTALL_SCRIPTS=0
INSTALL_KNOWLEDGE=0
INSTALL_CLI=0

declare -a ENABLED_AGENTS=() INSTALL_CATEGORIES=() FROM_PATHS=() RESOLVED_PACKAGE_SPECS=()
# name -> abs path of CLI package dir (has install.yaml)
declare -A CLI_SOURCES=()
# category/base -> stale managed entry whose IDE links may need cleanup
declare -A PRUNED_AGENT_RESOURCES=()
# 显式点名的发布技能（包名或单个技能根路径）；未点名时保留旧安装但不新增。
declare -A EXPLICIT_PUBLISH_SKILLS=()
# 直接给出的单个发布技能路径：路径 -> 名称；用于规划完整依赖闭包。
declare -A EXPLICIT_PUBLISH_SKILL_PATHS=()
declare -A PUBLISH_META_CLOSURE_CACHE=()

# shellcheck source=agent-cli.sh
source "${SCRIPT_DIR}/agent-cli.sh"

# 按资源用途排除研发材料；references/README.md 与运行时校验仍须安装。
readonly -a AGENT_DEV_EXCLUDES=(tests evals __pycache__ .pytest_cache .hypothesis .DS_Store '*.pyc' '*.pyo' test-core.sh grader.md)
readonly -a AGENT_INSTALL_EXCLUDES=(README README.md readme.md "${AGENT_DEV_EXCLUDES[@]}")
# agent-install 本地规则：默认不安装发布技能；只有显式点名（包名或单个技能根路径）才越过。
readonly -a AGENT_PUBLISH_SKILLS=(agent-publish kb-publish)

agent_matches_exclusion() {
  local base="${1:?}" pattern
  shift
  for pattern in "$@"; do
    [[ "$base" == $pattern ]] && return 0
  done
  return 1
}

# 发布技能是否属于本地默认跳过规则（仅配合显式选择判断，不改写其他分类）。
agent_install_is_default_excluded_publish_skill() {
  local name="${1:?}"
  local skill
  for skill in "${AGENT_PUBLISH_SKILLS[@]}"; do
    [[ "$name" == "$skill" ]] && return 0
  done
  return 1
}

agent_install_publish_skill_default_excluded() {
  local name="${1:?}"
  agent_install_is_default_excluded_publish_skill "$name" || return 1
  [[ -n "${EXPLICIT_PUBLISH_SKILLS[$name]+x}" ]] && return 1
  return 0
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

# 一次进程读完安装范围内的清单，避免按包反复拉起 Python。
declare -A AGENT_INSTALL_INCLUDE_STATUS=()
declare -A AGENT_INSTALL_INCLUDE_LIST=()
AGENT_INSTALL_MANIFEST_CACHE_READY=0

agent_install_manifest_key() {
  local manifest="$1" dir
  dir="$(cd "$(dirname "$manifest")" && pwd -P)"
  printf '%s\n' "$dir/$(basename "$manifest")"
}

agent_install_load_manifest_cache() {
  (( AGENT_INSTALL_MANIFEST_CACHE_READY == 0 )) || return 0
  local python catalog raw line key status includes
  python="$(agent_install_venv_python)"
  catalog="${CFG[repo_root]:-}"
  if ! raw="$("$python" -B - "$catalog" "${FROM_PATHS[@]+"${FROM_PATHS[@]}"}" <<'PY'
import os
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    raise SystemExit(3)

roots = []
catalog = sys.argv[1]
if catalog:
    base = Path(catalog)
    agent = base / "agent"
    roots.append(agent if agent.is_dir() else base)
for extra in sys.argv[2:]:
    if extra:
        roots.append(Path(extra))

seen = set()
for root in roots:
    if not root.exists():
        continue
    manifests = [root] if root.name == "manifest.yaml" else list(root.rglob("manifest.yaml"))
    for manifest in manifests:
        if not manifest.is_file():
            continue
        key = str(manifest.resolve())
        if key in seen:
            continue
        seen.add(key)
        data = yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}
        distribution = data.get("distribution") if isinstance(data, dict) else None
        if isinstance(distribution, dict) and "include" in distribution:
            include = distribution.get("include") or []
            items = []
            if isinstance(include, list):
                for item in include:
                    text = str(item).strip().lstrip("/")
                    if text:
                        items.append(text)
            print(f"{key}\t0\t{os.pathsep.join(items)}")
        else:
            print(f"{key}\t2\t")
PY
)"; then
    AGENT_INSTALL_MANIFEST_CACHE_READY=1
    return 0
  fi
  while IFS=$'\t' read -r key status includes; do
    [[ -n "$key" ]] || continue
    AGENT_INSTALL_INCLUDE_STATUS["$key"]="$status"
    AGENT_INSTALL_INCLUDE_LIST["$key"]="$includes"
  done <<<"$raw"
  AGENT_INSTALL_MANIFEST_CACHE_READY=1
}

# 清单声明了 distribution.include 时只复制这些路径；没有该字段则沿用整树排除规则。
agent_install_manifest_include_status() {
  local manifest="$1" python key status
  agent_install_load_manifest_cache || true
  key="$(agent_install_manifest_key "$manifest")"
  if [[ -n "${AGENT_INSTALL_INCLUDE_STATUS[$key]+x}" ]]; then
    status="${AGENT_INSTALL_INCLUDE_STATUS[$key]}"
    return "$status"
  fi
  python="$(agent_install_venv_python)"
  "$python" -B - "$manifest" <<'PY'
import sys
from pathlib import Path
try:
    import yaml
except ImportError:
    raise SystemExit(3)
data = yaml.safe_load(Path(sys.argv[1]).read_text(encoding="utf-8")) or {}
distribution = data.get("distribution") if isinstance(data, dict) else None
if isinstance(distribution, dict) and "include" in distribution:
    raise SystemExit(0)
raise SystemExit(2)
PY
}

# 任一段命中排除表就不复制。include 写了 tests、evals 或 grader.md 也一样。
# references/README.md 仍是唯一的 README 例外。
agent_install_rel_excluded() {
  local rel="$1" part rest base
  rel="${rel#./}"
  rel="${rel%/}"
  [[ -n "$rel" && "$rel" != "." ]] || return 1
  rest="$rel"
  while [[ "$rest" == */* ]]; do
    part="${rest%%/*}"
    if agent_matches_exclusion "$part" "${AGENT_INSTALL_EXCLUDES[@]}"; then
      return 0
    fi
    rest="${rest#*/}"
  done
  base="${rel##*/}"
  if [[ "$base" == README.md && ( "$rel" == references/README.md || "$rel" == */references/README.md ) ]]; then
    return 1
  fi
  if agent_matches_exclusion "$base" "${AGENT_INSTALL_EXCLUDES[@]}"; then
    return 0
  fi
  return 1
}

agent_install_select_included_file() {
  local src_file="$1" src_root="$2" dst="$3"
  local -n _selected="${4:?}"
  local rel
  rel="${src_file#"$src_root"/}"
  agent_install_rel_excluded "$rel" && return 0
  ensure_dir "$(dirname "$dst/$rel")"
  copy_file_plain "$src_file" "$dst/$rel"
  _selected["$rel"]=1
}

# 本次 include 没选中的目标文件要删掉，包括上次安装留下的 grader.md。
agent_install_prune_unselected() {
  local dst="$1"
  local -n _keep="${2:?}"
  local file rel
  dry_run_enabled && return 0
  [[ -d "$dst" ]] || return 0
  while IFS= read -r -d '' file; do
    rel="${file#"$dst"/}"
    [[ -n "${_keep[$rel]+x}" ]] && continue
    rm -f -- "$file"
  done < <(find "$dst" \( -type f -o -type l \) -print0)
  while IFS= read -r -d '' file; do
    [[ "$file" == "$dst" ]] && continue
    rmdir "$file" 2>/dev/null || true
  done < <(find "$dst" -depth -type d -print0)
}

AGENT_INSTALL_CLONEFILE_STATE=0

agent_install_clonefile_available() {
  local probe
  if (( AGENT_INSTALL_CLONEFILE_STATE == 1 )); then
    return 0
  fi
  if (( AGENT_INSTALL_CLONEFILE_STATE == 2 )); then
    return 1
  fi
  have_cmd ditto || {
    AGENT_INSTALL_CLONEFILE_STATE=2
    return 1
  }
  probe="$(mktemp "${TMPDIR:-/tmp}/agent-install-clone.XXXXXX")"
  if ditto --clone "$probe" "${probe}.clone" >/dev/null 2>&1; then
    rm -f "$probe" "${probe}.clone"
    AGENT_INSTALL_CLONEFILE_STATE=1
    return 0
  fi
  rm -f "$probe" "${probe}.clone"
  AGENT_INSTALL_CLONEFILE_STATE=2
  return 1
}

agent_install_mark_included_files() {
  local dst_root="$1" tree="$2"
  local -n _selected="${3:?}"
  local file rel
  [[ -d "$tree" ]] || return 0
  while IFS= read -r -d '' file; do
    rel="${file#"$dst_root"/}"
    if agent_install_rel_excluded "$rel"; then
      rm -f -- "$file"
      continue
    fi
    _selected["$rel"]=1
  done < <(find "$tree" -type f -print0)
  while IFS= read -r -d '' file; do
    rel="${file#"$dst_root"/}"
    if agent_install_rel_excluded "$rel"; then
      rm -f -- "$file"
    fi
  done < <(find "$tree" -type l -print0)
  while IFS= read -r -d '' file; do
    [[ "$file" == "$tree" ]] && continue
    rmdir "$file" 2>/dev/null || true
  done < <(find "$tree" -depth -type d -print0)
}

agent_install_copy_included_dir() {
  local src_dir="$1" dst_dir="$2" src_root="$3" dst_root="$4" selected_name="${5:?}"
  local file
  if dry_run_enabled; then
    while IFS= read -r -d '' file; do
      agent_install_select_included_file "$file" "$src_root" "$dst_root" "$selected_name"
    done < <(find "$src_dir" -type f -print0)
    return 0
  fi
  ensure_dir "$(dirname "$dst_dir")"
  if [[ ! -e "$dst_dir" && ! -L "$dst_dir" ]] && agent_install_clonefile_available; then
    ditto --clone "$src_dir" "$dst_dir"
  elif have_cmd rsync; then
    local -a rsync_args=(--delete-excluded --include 'references/README.md' --include '**/references/README.md')
    if [[ "$src_dir" == */references ]]; then
      rsync_args+=(--include /README.md)
    fi
    local pattern
    for pattern in "${AGENT_INSTALL_EXCLUDES[@]}"; do
      rsync_args+=(--exclude "$pattern")
    done
    sync_dir "$src_dir" "$dst_dir" "${rsync_args[@]}"
  else
    while IFS= read -r -d '' file; do
      agent_install_select_included_file "$file" "$src_root" "$dst_root" "$selected_name"
    done < <(find "$src_dir" -type f -print0)
    return 0
  fi
  agent_install_mark_included_files "$dst_root" "$dst_dir" "$selected_name"
}

agent_install_sync_included_tree() {
  local src="$1" dst="$2" python rel file key cached
  local -a includes=()
  local -A selected=()
  agent_install_load_manifest_cache || true
  key="$(agent_install_manifest_key "$src/manifest.yaml")"
  cached="${AGENT_INSTALL_INCLUDE_LIST[$key]-}"
  if [[ -n "${AGENT_INSTALL_INCLUDE_STATUS[$key]+x}" ]]; then
    if [[ -n "$cached" ]]; then
      IFS=':' read -r -a includes <<<"$cached"
    fi
  else
    python="$(agent_install_venv_python)"
    while IFS= read -r rel; do
      [[ -n "$rel" ]] && includes+=("$rel")
    done < <("$python" -B - "$src/manifest.yaml" <<'PY'
import os
import subprocess
import sys
from pathlib import Path
import yaml
data = yaml.safe_load(Path(sys.argv[1]).read_text(encoding="utf-8")) or {}
include = ((data.get("distribution") or {}).get("include")) or []
for item in include:
    text = str(item).strip().lstrip("/")
    if text:
        print(text)
PY
)
  fi
  ensure_dir "$dst"
  for rel in "${includes[@]}"; do
    rel="${rel#./}"
    rel="${rel%/}"
    [[ -n "$rel" ]] || continue
    [[ -e "$src/$rel" || -L "$src/$rel" ]] || continue
    if agent_install_rel_excluded "$rel"; then
      continue
    fi
    if [[ -d "$src/$rel" && ! -L "$src/$rel" ]]; then
      agent_install_copy_included_dir "$src/$rel" "$dst/$rel" "$src" "$dst" selected
    else
      agent_install_select_included_file "$src/$rel" "$src" "$dst" selected
    fi
  done
  agent_install_prune_unselected "$dst" selected
}

# rsync 与 cp 回退共享同一排除表；更新时移除同步目录内的旧研发材料。
sync_runtime_tree() {
  local src="$1" dst="$2"
  # 安装操作明确授权受管资源更新；局部变量不改变调用方覆盖策略。
  local IO_FORCE=1
  local pattern include_status=0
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
  if [[ -f "$src/manifest.yaml" ]]; then
    agent_install_manifest_include_status "$src/manifest.yaml" || include_status=$?
    if (( include_status == 0 )); then
      agent_install_sync_included_tree "$src" "$dst"
      return 0
    elif (( include_status != 2 )); then
      error "无法读取 distribution.include: $src/manifest.yaml"
    fi
  fi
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
      semantics|layouts|protocols|modules)
        ensure_symlink "$store/$category" "$agent_dir/$category"
        continue
        ;;
    esac

    ensure_dir "$agent_dir/$category"
    if [[ -n "${INSTALL_PLAN_JSON:-}" && "$category" == skills ]]; then
      # 包计划只激活本次选中的技能，避免从源目录为未安装的技能建断链。
      for base in "${PLAN_SKILLS[@]}"; do
        ensure_symlink "$store/skills/$base" "$agent_dir/skills/$base"
      done
      continue
    fi
    source_dir=""
    [[ -n "${CFG[repo_root]}" ]] && source_dir="${CFG[repo_root]}/agent/$category"
    local -A seen=()
    local -a items=()
    # 顶层非元库条目被保留。
    if [[ -n "$source_dir" ]]; then
      items+=("$source_dir"/*)
    fi
    items+=("$store/$category"/*)
    if [[ -n "$source_dir" ]]; then
      append_hidden_development_items items "$source_dir" "$store/$category" "$agent_dir/$category"
    else
      append_hidden_development_items items "$store/$category" "$agent_dir/$category"
    fi
    for item in "${items[@]}"; do
      base="${item##*/}"
      if [[ "$item" != */references/README.md ]] && agent_matches_exclusion "$base" "${AGENT_INSTALL_EXCLUDES[@]}"; then
        # 仅清理此前指向本实体树的研发链接，保留 IDE 自有文件及其他链接。
        if [[ -z "$source_dir" || -e "$source_dir/$base" || -L "$source_dir/$base" ]] \
          && agent_matches_exclusion "$base" "${AGENT_DEV_EXCLUDES[@]}" \
          && symlink_points_to "$agent_dir/$category/$base" "$store/$category/$base"; then
          remove_installed_development_resource "$agent_dir/$category/$base"
        fi
        continue
      fi
      [[ -n "${seen[$base]:-}" ]] && continue
      seen[$base]=1
      # 默认跳过发布技能：不新增 IDE 链接，也不改写既有链接。
      if agent_install_publish_skill_default_excluded "$base"; then
        continue
      fi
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
  local previous_entry
  local -A previous_set=()
  for previous_entry in "${previous[@]}"; do
    previous_set["$previous_entry"]=1
  done

  local _nullglob_was_set=1
  nullglob_enable _nullglob_was_set
  items=("$src_root"/*)
  append_hidden_development_items items "$src_root"
  for item in "${items[@]}"; do
    base="${item##*/}"
    [[ -n "${seen[$base]:-}" ]] && continue
    seen[$base]=1
    # 默认跳过发布技能：不复制、不清理旧实体或 IDE 链接。
    # 旧安装已登记的归属记录项按原位置保留；新安装不登记该项。
    if agent_install_publish_skill_default_excluded "$base"; then
      if [[ -n "${previous_set[$base]:-}" ]]; then
        current+=("$base")
        current_set[$base]=1
      fi
      continue
    fi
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
    # 默认跳过不删除旧安装的发布技能、IDE 链接与归属记录：原样保留在清单中。
    if agent_install_publish_skill_default_excluded "$base"; then
      current+=("$base")
      current_set[$base]=1
      continue
    fi
    agent_install_prune_category_entry "$dst_rel" "$base" "$dst_dir"
  done
  agent_install_manifest_write "$dst_rel" "$owner_key" "${current[@]}"
}

install_agent_resource() {
  local label="$1" src_rel="$2" dst_rel="$3"
  install_agent_resource_from "$label" "${CFG[repo_root]}/${src_rel}" "$dst_rel"
}

# 分类名集合：rules|modules|skills|scripts|semantics|layouts|protocols|cli（knowledge|references 为兼容别名）
agent_install_is_category_name() {
  case "$1" in
    rules|modules|skills|scripts|semantics|layouts|protocols|knowledge|references|cli) return 0 ;;
    *) return 1 ;;
  esac
}

agent_install_is_cli_package_dir() {
  local path="$1"
  [[ -d "$path" && -f "$path/install.yaml" && -f "$path/pyproject.toml" ]]
}

# 解析 --from：输出 kind 与绝对路径。
# kind=meta|agent|category|cli|cli_bundle|skill|skills_bundle
# 将直接给出的单个发布技能目录登记为显式路径；父目录与整树不会进入这里。
# 目录名命中发布技能即视为显式，后续必须经清单规划，禁止回退到无依赖复制。
agent_install_is_publish_skill_root() {
  local path="$1" name
  path="$(strip_trailing_slash "$(abs_path "$path")")"
  [[ -d "$path" && -f "$path/SKILL.md" && -f "$path/manifest.yaml" ]] || return 1
  name="${path##*/}"
  agent_install_is_default_excluded_publish_skill "$name"
}

agent_install_publish_skill_name_for_path() {
  local path="$1" name
  path="$(strip_trailing_slash "$(abs_path "$path")")"
  name="${path##*/}"
  agent_install_is_publish_skill_root "$path" || return 1
  printf '%s\n' "$name"
}

agent_install_collect_explicit_publish_paths() {
  EXPLICIT_PUBLISH_SKILL_PATHS=()
  local raw path name
  for raw in "${FROM_PATHS[@]+"${FROM_PATHS[@]}"}"; do
    path="$(strip_trailing_slash "$(abs_path "$raw")")"
    [[ -d "$path" ]] || continue
    name="$(agent_install_publish_skill_name_for_path "$path" 2>/dev/null || true)"
    [[ -n "$name" ]] || continue
    EXPLICIT_PUBLISH_SKILL_PATHS["$path"]="$name"
  done
}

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
    if agent_install_is_default_excluded_publish_skill "$base"; then
      [[ -f "$path/manifest.yaml" ]] || error "--from 发布技能根缺少 manifest.yaml: $raw"
    fi
    printf '%s\t%s\n' skill "$path"
    return 0
  fi
  for child in rules modules skills scripts semantics layouts protocols knowledge references cli; do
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
    install_agent_resource_from "$category ($label)" "$agent_root/$category" "$category"
  done
  if agent_install_category_selected scripts; then
    local foundation="$agent_root/modules/core/foundation/scripts"
    if [[ -d "$foundation/lib" && -f "$foundation/lib/docs-core.sh" ]]; then
      agent_install_materialize_foundation_scripts "$foundation"
    elif [[ -n "${CFG[repo_root]:-}" && -d "${CFG[repo_root]}/agent/modules/core/foundation/scripts/lib" ]]; then
      agent_install_materialize_foundation_scripts
    fi
  fi
  # scripts、rules 和 knowledge 共享同一套正式模块。
  if (( INSTALL_SCRIPTS == 1 || INSTALL_RULES == 1 || INSTALL_KNOWLEDGE == 1 )) && [[ -d "$agent_root/modules" ]]; then
    install_agent_resource_from "modules ($label)" "$agent_root/modules" "modules"
    local _has_modules=0 _cat
    for _cat in "${INSTALL_CATEGORIES[@]}"; do
      [[ "$_cat" == modules ]] && _has_modules=1 && break
    done
    (( _has_modules == 0 )) && INSTALL_CATEGORIES+=(modules)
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
    agent_install_publish_skill_default_excluded "${skill_dir##*/}" && continue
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
    # 技能父目录中的发布技能不算显式选择；单技能路径已登记 EXPLICIT_PUBLISH_SKILLS。
    agent_install_publish_skill_default_excluded "$name" && continue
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
          install_agent_resource_from "$base (from:$raw)" "$path" "$base"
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
        if agent_install_is_default_excluded_publish_skill "${path##*/}"; then
          [[ -f "$path/manifest.yaml" ]] || error "--from 发布技能根缺少 manifest.yaml: $raw"
          EXPLICIT_PUBLISH_SKILLS[${path##*/}]=1
        fi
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

# P1 只登记解析入口。预览、写锁与安装顺序切换留到 P7。
# AGENT_INSTALL_RESOLVE_PACKAGES 默认关闭，打开时也不在这里写盘。
agent_install_resolve_packages_hook() {
  if [[ "${AGENT_INSTALL_RESOLVE_PACKAGES:-0}" != "1" ]]; then
    return 0
  fi
  return 0
}

# 依赖求解复用 resolve_packages。失败时只报告，不在这里写盘。
agent_install_mark_explicit_publish_packages() {
  local list="${1:-}" name
  [[ -n "$list" ]] || return 0
  IFS=',' read -r -a _names <<<"$list"
  for name in "${_names[@]}"; do
    name="${name//[[:space:]]/}"
    [[ -n "$name" ]] || continue
    agent_install_is_default_excluded_publish_skill "$name" && EXPLICIT_PUBLISH_SKILLS[$name]=1
  done
  return 0
}

# 环境变量入口冻结为包名集合：路径 token 在任何写入前失败。
agent_install_validate_env_packages() {
  [[ -n "${AGENT_INSTALL_PACKAGES:-}" ]] || return 0
  local raw="${AGENT_INSTALL_PACKAGES}" token rest
  [[ "$raw" != *',' ]] || error "AGENT_INSTALL_PACKAGES 不能包含空值"
  rest="$raw"
  while [[ -n "$rest" ]]; do
    if [[ "$rest" == *','* ]]; then
      token="${rest%%,*}"
      rest="${rest#*,}"
    else
      token="$rest"
      rest=""
    fi
    token="${token#"${token%%[![:space:]]*}"}"
    token="${token%"${token##*[![:space:]]}"}"
    [[ -n "$token" ]] || error "AGENT_INSTALL_PACKAGES 不能包含空值"
    agent_install_is_package_name "$token" \
      || error "AGENT_INSTALL_PACKAGES 只接受包名（逗号分隔），不接受路径: $token"
  done
  return 0
}

agent_install_resolve_requested_packages() {
  [[ -n "${AGENT_INSTALL_PACKAGES:-}" ]] || return 0
  local catalog resolver python output status line
  if [[ -d "${CFG[repo_root]}/agent" ]]; then
    catalog="${CFG[repo_root]}/agent"
  else
    catalog="${CFG[repo_root]}"
  fi
  resolver="$(cd "${SCRIPT_DIR}/../../../modules/platform/distribution/src" && pwd)"
  python="$(agent_install_venv_python)"
  set +e
  output="$("$python" -B - "$catalog" "$resolver" <<'PY'
import os
import sys
from pathlib import Path

import yaml

catalog = Path(sys.argv[1])
sys.path.insert(0, sys.argv[2])
from packages import PackageResolveError, resolve_packages

names = [part.strip() for part in os.environ.get("AGENT_INSTALL_PACKAGES", "").split(",") if part.strip()]
try:
    order = resolve_packages(names, catalog)
except PackageResolveError as exc:
    print(exc.chain, file=sys.stderr)
    raise SystemExit(2)
except ValueError as exc:
    print(str(exc), file=sys.stderr)
    raise SystemExit(2)
found = {}
for path in catalog.rglob("manifest.yaml"):
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if isinstance(data, dict) and data.get("name"):
        found[str(data["name"])] = path.parent
for name in order:
    directory = found.get(name)
    if directory is None:
        print(f"缺少包目录: {name}", file=sys.stderr)
        raise SystemExit(2)
    print(f"{name}\t{directory}")
PY
)"
  status=$?
  set -e
  if (( status != 0 )); then
    error "依赖未解决，未写入安装树"
  fi
  RESOLVED_PACKAGE_SPECS=()
  while IFS= read -r line; do
    [[ -n "$line" ]] && RESOLVED_PACKAGE_SPECS+=("$line")
  done <<<"$output"
}

agent_install_copy_resolved_packages() {
  local spec name src agent_root rel dest
  (( ${#RESOLVED_PACKAGE_SPECS[@]} > 0 )) || return 0
  agent_root="$(cd "${CFG[repo_root]}/agent" && pwd -P)"
  for spec in "${RESOLVED_PACKAGE_SPECS[@]}"; do
    name="${spec%%$'\t'*}"
    src="${spec#*$'\t'}"
    src="$(cd "$src" && pwd -P)"
    [[ "$src" == "$agent_root/"* ]] || error "包不在 agent 树内: $name"
    rel="${src#"$agent_root"/}"
    dest="$(agent_store_root)/$rel"
    ensure_dir "$(dirname "$dest")"
    sync_runtime_tree "$src" "$dest"
  done
}

# 旧命令只转发到 modules。以受管目录同步，升级时清除旧版复制的研发工具。
agent_install_runtime_commands() {
  local dest="$1" stage
  [[ "${CFG[dry_run]}" != 1 ]] || return 0
  stage="$(mktemp -d)"
  "$(agent_install_venv_python)" -B - "$stage" <<'PYTHON'
import sys
from pathlib import Path

commands = {
    "validate-knowledge.sh": "knowledge/instance/cli/scripts/validate-knowledge.sh",
    "validate-ontology.sh": "knowledge/ontology/cli/scripts/validate-ontology.sh",
    "validate_knowledge.py": "knowledge/instance/cli/scripts/validate_knowledge.py",
    "knowledge-evidence.py": "knowledge/instance/cli/scripts/knowledge-evidence.py",
    "federation-link/docs-link.sh": "knowledge/federation/docs-link.sh",
    "federation-write.py": "knowledge/federation/federation-write.py",
    "function_labels.py": "sdx/architecture/labels.py",
    "upgrade-compat.py": "platform/distribution/upgrade/upgrade-compat.py",
}
for name, target in commands.items():
    script = Path(sys.argv[1]) / name
    script.parent.mkdir(parents=True, exist_ok=True)
    if script.suffix == ".sh":
        relative = "../" * (2 + name.count("/"))
        body = f"""#!/usr/bin/env bash
set -eu
home="$(cd "$(dirname "$0")/{relative}" && pwd)"
exec "$BASH" "$home/modules/{target}" "$@"
"""
    else:
        body = f"""#!/usr/bin/env python3
import os, sys
from pathlib import Path
home = Path(__file__).resolve().parents[2]
os.environ["PYTHONPATH"] = str(home)
os.execv(sys.executable, [sys.executable, "-B", str(home / "modules/{target}"), *sys.argv[1:]])
"""
    script.write_text(body, encoding="utf-8")
    script.chmod(0o755)
PYTHON
  sync_runtime_tree "$stage" "$dest/tools"
  rm -rf "$stage"
}

# docs-core/lib 真源在 modules/core/foundation/scripts/；安装到 scripts/ 时物化实文件，避免薄包装在无 modules 的安装树断链。
agent_install_materialize_foundation_scripts() {
  local repo="${CFG[repo_root]:-}"
  local foundation scripts_dest
  foundation="${1:-$repo/agent/modules/core/foundation/scripts}"
  [[ -d "$foundation/lib" && -f "$foundation/lib/docs-core.sh" ]] || return 0
  scripts_dest="$(agent_store_root)/scripts"
  [[ -d "$scripts_dest" || -L "$scripts_dest" ]] || ensure_dir "$scripts_dest"
  sync_runtime_tree "$foundation/lib" "$scripts_dest/lib"
  agent_install_runtime_commands "$scripts_dest"
  if ! cmp -s "$foundation/lib/docs-core.sh" "$scripts_dest/docs-core.sh"; then
    io_copy_file "$foundation/lib/docs-core.sh" "$scripts_dest/docs-core.sh"
  fi
}

agent_install_install() {
  agent_install_resolve_packages_hook
  agent_install_copy_resolved_packages
  local category child
  local -a skill_dirs=()
  if [[ -n "${CFG[repo_root]}" ]]; then
    for category in "${INSTALL_CATEGORIES[@]}"; do
      [[ -d "${CFG[repo_root]}/agent/$category" ]] || continue
      install_agent_resource "$category" "agent/$category" "$category"
    done
    if agent_install_category_selected scripts; then
      agent_install_materialize_foundation_scripts
    fi
    # 模块随所选能力安装，分类检查仍允许旧布局。
    if (( INSTALL_SCRIPTS == 1 || INSTALL_RULES == 1 || INSTALL_KNOWLEDGE == 1 )) && [[ -d "${CFG[repo_root]}/agent/modules" ]]; then
      install_agent_resource "modules" "agent/modules" "modules"
      local _has_modules=0 _cat
      for _cat in "${INSTALL_CATEGORIES[@]}"; do
        [[ "$_cat" == modules ]] && _has_modules=1 && break
      done
      (( _has_modules == 0 )) && INSTALL_CATEGORIES+=(modules)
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


# 复用现有求解器检查候选目录能解析发布技能的完整依赖闭包。
# 多候选批量检查，避免每个候选目录都拉起一次 Python。
agent_install_publish_closure_cache() {
  local key="$1" value="$2"
  PUBLISH_META_CLOSURE_CACHE["$key"]="$value"
}


agent_install_publish_meta_has_closure() {
  local catalog="$1" skill_name="${2:-}" python resolver key
  [[ -n "$skill_name" ]] || return 1
  key="$catalog	$skill_name"
  if [[ -n "${PUBLISH_META_CLOSURE_CACHE[$key]+x}" ]]; then
    [[ "${PUBLISH_META_CLOSURE_CACHE[$key]}" == 1 ]]
    return
  fi
  python="$(agent_install_venv_python)"
  resolver="$(cd "${SCRIPT_DIR}/../../../modules/platform/distribution/src" && pwd)"
  if "$python" -B - "$catalog" "$resolver" "$skill_name" <<'PY_CODE' >/dev/null 2>&1
import sys
sys.path.insert(0, sys.argv[2])
from packages import PackageResolveError, resolve_packages
try:
    resolve_packages([sys.argv[3]], sys.argv[1])
except (PackageResolveError, ValueError, OSError):
    raise SystemExit(1)
PY_CODE
  then
    agent_install_publish_closure_cache "$key" 1
    return 0
  fi
  agent_install_publish_closure_cache "$key" 0
  return 1
}

# 从单个发布技能路径向上找唯一可解析其依赖闭包的元库根。
# 显式 --meta 优先；未给时无候选或多个候选均在写入前失败。
agent_install_infer_publish_meta_root() {
  local skill_path="$1" skill_name="$2" explicit="${CFG[repo_root]:-}"
  local explicit_root explicit_catalog path catalog found=""
  local seen_key

  skill_path="$(strip_trailing_slash "$(abs_path "$skill_path")")"
  if [[ -n "$explicit" ]]; then
    explicit_root="$(strip_trailing_slash "$(abs_path "$explicit")")"
    if [[ -d "$explicit_root/agent" ]]; then
      explicit_catalog="$explicit_root/agent"
    else
      explicit_catalog="$explicit_root"
    fi
    [[ -f "$explicit_catalog/skills/$skill_name/manifest.yaml" ]] \
      || error "显式 --meta 缺少发布技能清单: $skill_name ($explicit_root)"
    agent_install_publish_meta_has_closure "$explicit_catalog" "$skill_name" \
      || error "显式 --meta 的发布技能依赖未解决: $skill_name ($explicit_root)"
    printf '%s\n' "$explicit_root"
    return 0
  fi

  local -A seen=()
  path="$skill_path"
  while [[ "$path" != "/" && -n "$path" ]]; do
    for catalog in "$path" "$path/agent"; do
      [[ -f "$catalog/skills/$skill_name/manifest.yaml" ]] || continue
      [[ "$(strip_trailing_slash "$(abs_path "$catalog/skills/$skill_name")")" == "$skill_path" ]] || continue
      catalog="$(strip_trailing_slash "$(abs_path "$catalog")")"
      seen_key="$catalog"
      [[ -n "${seen[$seen_key]:-}" ]] && continue
      seen["$seen_key"]=1
      agent_install_publish_meta_has_closure "$catalog" "$skill_name" || continue
      local inferred_root="$catalog"
      [[ "${catalog##*/}" == agent ]] && inferred_root="$(dirname "$catalog")"
      if [[ -n "$found" && "$found" != "$inferred_root" ]]; then
        error "发布技能来源不唯一，拒绝写入: $skill_path"
      fi
      found="$inferred_root"
    done
    path="$(dirname "$path")"
  done
  [[ -n "$found" ]] || error "无法推断发布技能元库根（无候选或依赖不完整）: $skill_path"
  printf '%s\n' "$found"
}

# 将显式单发布技能路径合并进一次包计划；保留其他非发布路径继续按原逻辑安装。
agent_install_resolve_explicit_publish_paths() {
  (( ${#EXPLICIT_PUBLISH_SKILL_PATHS[@]} > 0 )) || return 0
  local raw path name meta chosen="" catalog chosen_catalog=""
  local -a names=() remaining=()
  local -A name_seen=()
  for raw in "${FROM_PATHS[@]+"${FROM_PATHS[@]}"}"; do
    path="$(strip_trailing_slash "$(abs_path "$raw")")"
    name="${EXPLICIT_PUBLISH_SKILL_PATHS[$path]:-}"
    if [[ -z "$name" ]]; then
      remaining+=("$raw")
      continue
    fi
    meta="$(agent_install_infer_publish_meta_root "$path" "$name")"
    catalog="$meta"
    [[ -d "$catalog/agent" ]] && catalog="$catalog/agent"
    catalog="$(strip_trailing_slash "$(abs_path "$catalog")")"
    if [[ -n "$chosen_catalog" && "$catalog" != "$chosen_catalog" ]]; then
      error "多个发布技能来自不同元库，拒绝写入: $path"
    fi
    if [[ -z "$chosen" ]]; then
      chosen="$meta"
      chosen_catalog="$catalog"
      CFG[repo_root]="$meta"
    fi
    if [[ -z "${name_seen[$name]:-}" ]]; then
      name_seen["$name"]=1
      names+=("$name")
    fi
  done
  local joined="" name
  for name in "${names[@]}"; do
    [[ -n "$joined" ]] && joined+=","
    joined+="$name"
  done
  if [[ -n "$joined" ]]; then
    if [[ -n "${CFG[packages]:-}" ]]; then
      CFG[packages]+=",$joined"
    else
      CFG[packages]="$joined"
    fi
  fi
  FROM_PATHS=("${remaining[@]+"${remaining[@]}"}")
}

# 包清单预检：显式包选择必须能解析清单、依赖和版本区间。
# 目录发现允许无清单的分组导航；只有被选中的根包或依赖缺清单才失败。
agent_install_package_preflight() {
  [[ -n "${CFG[packages]:-}" || -n "${CFG[packages_file]:-}" || -n "${CFG[lock]:-}" ]] || return 0
  local catalog="${CFG[repo_root]:-}"
  local resolver python output status
  [[ -n "$catalog" ]] || error "包选择需要 --meta 或元库根"
  if [[ -d "$catalog/agent" ]]; then catalog="$catalog/agent"; fi
  resolver="$(cd "${SCRIPT_DIR}/../../../modules/platform/distribution/src" && pwd)"
  python="$(agent_install_venv_python)"
  set +e
  output="$("$python" -B - "$catalog" "$resolver" "${CFG[packages]:-}" "${CFG[packages_file]:-}" "${CFG[lock]:-}" "${CFG[scope]}" "${CFG[store_abs]}" <<'PY'
import json, os, sys
from pathlib import Path
catalog, resolver, requested, plan_file, lock_file = sys.argv[1:6]
sys.path.insert(0, resolver)
from install_plan import validate_retained_packages
from install_plan import InstallPlanError, build_install_plan, validate_lock, validate_plan_source, load_lock, serialize_plan
names=[x.strip() for x in requested.split(',') if x.strip()]
try:
    active_lock = Path(sys.argv[7]) / "manifest.lock"
    active = load_lock(active_lock) if active_lock.is_file() else []
    if plan_file:
        plan=json.loads(Path(plan_file).read_text(encoding='utf-8'))
        requested_names = plan.get("requested")
        if not isinstance(requested_names, list) or not requested_names:
            raise InstallPlanError("安装计划缺少 requested 包名")
        import re
        name_ok = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*(/[a-z0-9]+(-[a-z0-9]+)*)*$")
        for requested_name in requested_names:
            if not isinstance(requested_name, str) or not name_ok.fullmatch(requested_name):
                raise InstallPlanError(f"安装计划 requested 只接受包名，不接受路径: {requested_name}")
        validate_plan_source(plan, catalog)
    else:
        if not names:
            raise InstallPlanError('缺少包选择')
        target = os.environ.get("AGENT_INSTALL_TARGET", "")
        pins = {p["name"]: p["version"] for p in active if p["name"] not in names}
        plan = build_install_plan(catalog, names, target=target)
        if any(p["name"] in pins and pins[p["name"]] != p["version"] for p in plan["packages"]):
            plan = build_install_plan(catalog, names, target=target, pins=pins)
    validate_retained_packages(active_lock.parent, active, plan)
    roots = set(plan["requested"])
    shared = [p for p in active if p["name"] in plan["order"] and p["name"] not in roots]
    if shared:
        pinned = {p["name"] for p in shared}
        validate_lock({"packages": [p for p in plan["packages"] if p["name"] in pinned]}, shared)
    scope = sys.argv[6].lower()
    expected = {"s": "skill", "m": "module"}.get(scope)
    if expected:
        for item in plan["packages"]:
            if item["name"] in roots and item["kind"] != expected:
                raise InstallPlanError(f"scope={scope} 需要 {expected} 包: {item['name']}")
    if lock_file:
        validate_lock(plan, load_lock(lock_file))
except (InstallPlanError, ValueError, OSError) as exc:
    print(str(exc), file=sys.stderr)
    raise SystemExit(2)
sys.stdout.write(serialize_plan(plan))
PY
)"
  status=$?
  set -e
  (( status == 0 )) || error "安装预检失败，未写入安装树"
  INSTALL_PLAN_JSON="$output"
}

# 安装事务：包目录、manifest.lock、归属记录、平台发现入口和目标 IDE 链接一起提交或恢复。
agent_install_transaction_paths() {
  local output="$1" python catalog target="$2" agent
  python="$(agent_install_venv_python)"
  catalog="${CFG[repo_root]:-}"
  if [[ -d "$catalog/agent" ]]; then catalog="$catalog/agent"; fi
  PLAN_JSON="$output" "$python" - "$catalog" "${CFG[store_abs]}" "$target" "${ENABLED_AGENTS[*]}" <<'PY'
import json, os, sys
from pathlib import Path
plan = json.loads(os.environ["PLAN_JSON"])
catalog = Path(sys.argv[1]).resolve()
store = Path(sys.argv[2])
target = Path(sys.argv[3])
agents = sys.argv[4].split()
sys.path.insert(0, os.environ.get("TRANSACTION_RESOLVER", ""))
paths = [store / "manifest.lock", store / ".agent-install" / "ownership.json", store / "platform-discovery.json"]
for item in plan["packages"]:
    src = Path(item["source"]).resolve()
    rel = src.relative_to(catalog)
    paths.append(store / rel)
for agent in agents:
    paths.append(target / f".{agent}")
for path in paths:
    print(path)
PY
}

agent_install_apply_install_plan() {
  local output="$1" catalog="${CFG[repo_root]:-}" python spec names name src rel dst
  [[ -n "$output" ]] || return 0
  if [[ -d "$catalog/agent" ]]; then catalog="$catalog/agent"; fi
  python="$(agent_install_venv_python)"
  local backup transaction_resolver status
  transaction_resolver="$(cd "${SCRIPT_DIR}/../../../modules/platform/distribution/src" && pwd)"
  backup="$(mktemp -d "${TMPDIR:-/tmp}/agent-install-txn.XXXXXX")"
  local -a txn_paths=()
  while IFS= read -r rel; do [[ -n "$rel" ]] && txn_paths+=("$rel"); done < <(agent_install_transaction_paths "$output" "${CFG[target_abs]}")
  # 将路径列表编码为 NUL，避免子 shell 重新解析计划 JSON。
  local txn_paths_file="${backup}/paths.nul"
  printf '%s\0' "${txn_paths[@]}" > "$txn_paths_file"
  set +e
  (
    set -euo pipefail
    PYTHONPATH="$transaction_resolver${PYTHONPATH:+:$PYTHONPATH}" "$python" - "$backup" "$txn_paths_file" <<'PY'
import sys
from pathlib import Path
from transaction import begin_transaction
paths = Path(sys.argv[2]).read_bytes().split(b"\0")
begin_transaction(sys.argv[1], [p.decode() for p in paths if p])
PY
    local -a PLAN_SKILLS=()
    names="$(printf '%s\n' "$output" | "$python" -c 'import json,sys; print("\n".join(p["name"] for p in json.load(sys.stdin)["packages"]))')"
    while IFS= read -r name; do
      [[ -n "$name" ]] || continue
      spec="$(printf '%s\n' "$output" | "$python" -c 'import json,sys; n=sys.argv[1]; p=next(x for x in json.load(sys.stdin)["packages"] if x["name"]==n); print(p["source"]+"\t"+p["name"]+"\t"+(p.get("store_path") or ""))' "$name")"
      src="${spec%%$'\t'*}"; rest="${spec#*$'\t'}"; name2="${rest%%$'\t'*}"; rel="${rest#*$'\t'}"
      [[ "$rel" == skills/* ]] && PLAN_SKILLS+=("${rel#skills/}")
      dst="$(agent_store_root)/$rel"
      ensure_dir "$(dirname "$dst")"
      sync_runtime_tree "$src" "$dst"
    done <<<"$names"
    if [[ "${AGENT_INSTALL_INJECT:-}" == ownership ]]; then
      printf '%s\n' '归属记录更新失败' >&2
      exit 1
    fi
    TRANSACTION_RESOLVER="$transaction_resolver" PLAN_OUTPUT="$output" PLAN_STORE="$(agent_store_root)" PLAN_AGENTS="${ENABLED_AGENTS[*]}" "$python" - <<'PY'
import json, os, sys
from pathlib import Path
sys.path.insert(0, os.environ.get("TRANSACTION_RESOLVER", ""))
from transaction import merge_install_records, write_discovery, write_lock, write_ownership
store = Path(os.environ["PLAN_STORE"])
locked, owned = merge_install_records(store, json.loads(os.environ["PLAN_OUTPUT"]))
write_ownership(store, owned)
(store / "manifest.lock").write_text(write_lock(locked), encoding="utf-8")
if os.environ.get("AGENT_INSTALL_INJECT") == "discovery":
    print("平台发现入口切换失败", file=sys.stderr)
    raise SystemExit(1)
write_discovery(store, owned, os.environ.get("PLAN_AGENTS", "").split())
PY
    local agent
    for agent in "${ENABLED_AGENTS[@]}"; do
      link_store_into_agent_root "$agent"
    done
  )
  status=$?
  set -e
  if (( status != 0 )); then
    PYTHONPATH="$transaction_resolver${PYTHONPATH:+:$PYTHONPATH}" "$python" - "$backup" <<'PY'
import sys
from transaction import rollback_transaction
rollback_transaction(sys.argv[1])
PY
    rm -rf "$backup"
    return "$status"
  fi
  rm -rf "$backup"
}


# 在配置、包复制和链接变动前验证整套正式工具。纯分类来源沿用原有契约。
agent_install_check_runtime() {
  (( INSTALL_SCRIPTS || INSTALL_RULES || INSTALL_KNOWLEDGE )) || return 0
  local raw kind path
  local -a roots=()
  if [[ -n "${CFG[repo_root]:-}" ]]; then
    roots+=("${CFG[repo_root]}/agent")
  fi
  for raw in "${FROM_PATHS[@]}"; do
    IFS=$'\t' read -r kind path < <(agent_install_classify_from "$raw")
    case "$kind" in
      meta) roots+=("$path/agent") ;;
      agent) roots+=("$path") ;;
    esac
  done
  for path in "${roots[@]}"; do
    [[ -d "$path/modules/core/foundation" || -d "$path/modules/knowledge" ]] || continue
    "$(agent_install_venv_python)" -B - "$path/modules" <<'PYTHON' || error "正式工具不完整，未激活: $path"
import os
import subprocess
import sys
from pathlib import Path
import yaml

required = {
    "core/foundation/scripts/lib": "bash docsconfig docs_core",
    "knowledge/federation": "link rewrite_http write operations manifest links context topology relations plans plan_legacy plan_validation cli slots check recovery",
    "knowledge/instance/cli": "validate validate_python evidence evidence_reader upgrade ontology_profile command",
    "knowledge/ontology/cli": "validate scripts command",
    "sdx/architecture": "labels",
    "platform/distribution/upgrade": "api upgrade_compat docs_upgrade package_switch upgrade_source",
}
modules_root = Path(sys.argv[1])
for package, keys in required.items():
    root = modules_root / package
    manifest = root / "manifest.yaml"
    if not manifest.is_file():
        sys.exit(f"缺少必需清单: {manifest}")
    data = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    exports = data.get("exports") or {}
    include = data.get("distribution", {}).get("include") or []
    for item in include:
        resource = root / item
        if not resource.exists() or root.resolve() not in resource.resolve().parents:
            sys.exit(f"必需分发资源缺失或越界: {resource}")
    checked = set()
    for key in keys.split():
        entry = root / exports.get(key, "")
        if (not entry.is_file() or root.resolve() not in entry.resolve().parents
                or not any(root / item == entry or root / item in entry.parents for item in include)):
            sys.exit(f"缺少必需导出或未分发: {manifest} {key} -> {entry}")
        checked.add(entry.resolve())
    for item in include:
        resource = root / item
        if resource.is_file():
            checked.add(resource.resolve())
        elif resource.is_dir():
            checked.update(path.resolve() for path in resource.rglob("*") if path.is_file())
for manifest in sorted(modules_root.rglob("manifest.yaml")):
    root = manifest.parent
    try:
        data = yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        sys.exit(f"正式清单解析失败: {manifest}: {exc}")
    include = (data.get("distribution") or {}).get("include") or []
    for item in include:
        resource = root / item
        if not resource.exists() or root.resolve() not in resource.resolve().parents:
            sys.exit(f"必需分发资源缺失或越界: {resource}")
        paths = [resource.resolve()] if resource.is_file() else [
            path.resolve() for path in resource.rglob("*") if path.is_file()]
        checked.update(paths)
for path in sorted(checked):
    try:
        if path.suffix == ".py":
            compile(path.read_bytes(), str(path), "exec")
        elif path.suffix == ".sh" or path.read_bytes().startswith(b"#!/"):
            subprocess.run([os.environ.get("BASH5") or "/bin/bash", "-n", str(path)],
                           check=True, capture_output=True)
    except (OSError, SyntaxError, UnicodeDecodeError, subprocess.CalledProcessError) as exc:
        sys.exit(f"正式工具语法或资源检查失败: {path}: {exc}")
PYTHON
  done
}

agent_install_main() {
  agent_install_parse_args "$@"
  # 共享库也读这两个变量；预览与实跑统一以本次 CLI 为准。
  DRY_RUN="${CFG[dry_run]}"
  IO_DRY_RUN="${CFG[dry_run]}"
  agent_install_prepare
  agent_install_validate_env_packages
  agent_install_resolve_explicit_publish_paths
  agent_install_load_manifest_cache || true
  AGENT_INSTALL_TARGET="${CFG[target_abs]}" agent_install_package_preflight
  agent_install_mark_explicit_publish_packages "${CFG[packages]:-}"
  agent_install_mark_explicit_publish_packages "${AGENT_INSTALL_PACKAGES:-}"
  if [[ -n "${INSTALL_PLAN_JSON:-}" ]]; then
    agent_install_mark_explicit_publish_packages "$(
      printf '%s' "$INSTALL_PLAN_JSON" | "$(agent_install_venv_python)" -B -c 'import json,sys; print(",".join(p.get("name","") for p in json.load(sys.stdin).get("packages", [])))' 2>/dev/null || true
    )"
  fi
  if [[ -z "${INSTALL_PLAN_JSON:-}" ]]; then
    agent_install_check_runtime
    agent_install_resolve_requested_packages
  fi
  info "安装过滤：排除 ${AGENT_INSTALL_EXCLUDES[*]}；references/README.md 例外，保留运行时校验脚本。同步范围内旧研发资源与同一源陈旧类别根项会清理（.DS_Store）。"
  ensure_dir "$(agent_store_root)"
  if [[ -n "${INSTALL_PLAN_JSON:-}" ]]; then
    info "安装计划：${INSTALL_PLAN_JSON}"
    if [[ "${CFG[dry_run]}" == 1 ]]; then
      info "预览完成：agent-install（未写入）"
      return 0
    fi
    docsconfig_write_workspace "$(agent_store_root)" "${CFG[workspace]}" "${CFG[dry_run]}"
    agent_install_apply_install_plan "$INSTALL_PLAN_JSON"
    info "完成：agent-install"
    return 0
  fi
  docsconfig_write_workspace "$(agent_store_root)" "${CFG[workspace]}" "${CFG[dry_run]}"
  agent_install_install
  if [[ "${CFG[dry_run]}" == 1 ]]; then
    info "预览完成：agent-install（未写入）"
  else
    info "完成：agent-install"
  fi
}

agent_install_main "$@"
