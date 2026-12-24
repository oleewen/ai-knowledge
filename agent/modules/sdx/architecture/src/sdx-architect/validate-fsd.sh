#!/usr/bin/env bash
set -euo pipefail

if [[ "${1:-}" == --handoff ]]; then
  if [[ $# -ne 4 || -z "$2" || "$3" != --file || -z "$4" ]]; then
    printf '[ERROR] 用法: %s --handoff BASELINE.json --file PATH\n' "${0##*/}" >&2
    exit 2
  fi
  agent_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../../.." && pwd)"
  "$BASH" "$0" --strict --file "$4"
  PYTHONPATH="$agent_root" exec python3 -B -m modules.sdx.architecture.handoff FSD --baseline "$2" --file "$4"
fi

# FSD 功能规约结构校验：文件名与 fsds 落点一致性、parent 同链、refs/scope 形状、旧前缀拒绝。
# 不解析完整 YAML，不判断功能内容质量，不承担写前或会话确认门禁。
TARGET_FILE=''
STRICT=0
ERRORS=0
WARNINGS=0

usage() {
  cat <<'HELP'
用法：validate-fsd.sh [--strict] [--file <path>]
  --handoff BASELINE.json --file PATH  核验结构与正式交接基线
  --file <path>  校验单文件；相对路径以调用目录为准。省略时扫描 requirements/。
  --strict       有警告即失败；默认仅错误导致失败。
  --help         显示帮助，无需工程配置。
退出码：0 无错误（默认模式可能有警告）；1 校验失败；2 参数错误。
范围：文件名与落点目录一致性、parent 同链、refs/scope 形状、旧前缀拒绝。
不提供完整 YAML 语法校验；非模板表达会提示人工核对。
HELP
}

argument_error() { printf '[ERROR] %s\n' "$1" >&2; exit 2; }
while [[ $# -gt 0 ]]; do
  case "$1" in
    --file)
      [[ $# -ge 2 && -n "$2" && "$2" != --* ]] || argument_error '--file 需要非空文件路径'
      [[ -z "$TARGET_FILE" ]] || argument_error '--file 不可重复指定'
      TARGET_FILE="$2"
      [[ "$TARGET_FILE" == /* ]] || TARGET_FILE="$PWD/$TARGET_FILE"
      shift 2
      ;;
    --strict) STRICT=1; shift ;;
    --help|-h) usage; exit 0 ;;
    *) argument_error "未知参数: $1" ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_AGENT_HOME="$SCRIPT_DIR"
_sdx_agent_home_has_docsconfig() {
  local home="${1:?}"
  [[ -f "$home/modules/core/foundation/scripts/lib/docsconfig.sh" || -f "$home/scripts/lib/docsconfig.sh" ]]
}
_sdx_lib() {
  local home="${1:?}" name="${2:?}"
  if [[ -f "$home/modules/core/foundation/scripts/lib/$name" ]]; then
    printf '%s\n' "$home/modules/core/foundation/scripts/lib/$name"
  else
    printf '%s\n' "$home/scripts/lib/$name"
  fi
}

while ! _sdx_agent_home_has_docsconfig "$_AGENT_HOME"; do
  _sdx_parent="$(dirname "$_AGENT_HOME")"
  if [[ "$_sdx_parent" == "$_AGENT_HOME" ]]; then
    printf '[ERROR] 未找到 Agent 根\n' >&2
    exit 1
  fi
  _AGENT_HOME="$_sdx_parent"
done
unset _sdx_parent
if [[ -n "$TARGET_FILE" ]]; then
  DOC_ABS=''
  REQUIREMENTS_DIR=''
  _cfg_file="$(cd "$(dirname "$TARGET_FILE")" && while [[ "$PWD" != "/" ]]; do [[ -f .docsconfig ]] && { printf '%s' "$PWD/.docsconfig"; break; }; cd ..; done)"
  if [[ -n "$_cfg_file" ]]; then
    DOC_ABS="$(cd "$(dirname "$_cfg_file")" && pwd)"
    # shellcheck source=../../../scripts/lib/docsconfig.sh
    source "$(_sdx_lib "$_AGENT_HOME" "docsconfig.sh")"
    _repo_abs=''
    _doc_dir=''
    _agent_root=''
    _agent_dir=''
    if docsconfig_abs_for_config "$_cfg_file" _repo_abs DOC_ABS _doc_dir _agent_root KNOWLEDGE_TYPE _agent_dir >/dev/null 2>&1; then
      :
    fi
    KNOWLEDGE_TYPE="${KNOWLEDGE_TYPE:-$(grep '^KNOWLEDGE_TYPE=' "$_cfg_file" | head -1 | cut -d= -f2)}"
  else
    # Standalone fixture: infer docs root from a requirements/... path.
    _dir="$(dirname "$TARGET_FILE")"
    while [[ "$_dir" != "/" && "${_dir##*/}" != "requirements" ]]; do _dir="$(dirname "$_dir")"; done
    if [[ "${_dir##*/}" == "requirements" ]]; then DOC_ABS="$(dirname "$_dir")"; fi
  fi
else
  # shellcheck source=../../../scripts/lib/docsconfig.sh
  source "$(_sdx_lib "$_AGENT_HOME" "docsconfig.sh")"
  docsconfig_bootstrap_validate
  DOC_ABS="$(docsconfig_doc_abs)"
  REQUIREMENTS_DIR="${DOC_ABS}/requirements"
fi

info()    { printf '[INFO]  %s\n' "$1"; }
warn()    { printf '[WARN]  %s\n' "$1"; WARNINGS=$((WARNINGS + 1)); }
error()   { printf '[ERROR] %s\n' "$1"; ERRORS=$((ERRORS + 1)); }
success() { printf '[OK]    %s\n' "$1"; }

FSD_LABELS_FILE=''
cleanup_fsd_labels() {
  [[ -z "$FSD_LABELS_FILE" ]] || rm -f "$FSD_LABELS_FILE"
}
trap cleanup_fsd_labels EXIT

ensure_fsd_labels() {
  [[ -n "$FSD_LABELS_FILE" ]] && return 0
  FSD_LABELS_FILE="$(mktemp "${TMPDIR:-/tmp}/fsd-labels.XXXXXX")" || {
    error '无法创建 FSD 归属标签临时文件'
    return 1
  }
  local py="${SDX_PYTHON:-$(command -v python3 || true)}"
  if [[ -z "$py" ]]; then
    error '未找到 Python 3，无法从当前 APP/MS 实体派生 FSD 归属标签'
    return 1
  fi
  if ! PYTHONPATH="$_AGENT_HOME" "$py" -B -m modules.sdx.architecture.labels --docs-dir "$DOC_ABS" > "$FSD_LABELS_FILE"; then
    error '无法从当前 APP/MS 实体派生 FSD 归属标签'
    return 1
  fi
}

trim() {
  local value="$1"
  value="${value#"${value%%[![:space:]]*}"}"
  value="${value%"${value##*[![:space:]]}"}"
  printf '%s' "$value"
}

# 读取 frontmatter 单行标量值（仅模板表达形态）。
fm_value() {
  awk -v key="$2" '
    NR==1 { next }
    $0=="---" { exit }
    index($0, key ":")==1 {
      line=substr($0, length(key)+2)
      sub(/^[ \t]+/, "", line)
      sub(/^"/, "", line); sub(/"$/, "", line)
      print line
      exit
    }
  ' "$1"
}

# 读取 frontmatter 键的内联值。
fm_raw() {
  awk -v key="$2" '
    NR==1 { next }
    $0=="---" { exit }
    index($0, key ":")==1 {
      line=substr($0, length(key)+2)
      sub(/^[ \t]+/, "", line)
      print line
      exit
    }
  ' "$1"
}

# 读取 frontmatter 键的块内容（列表或嵌套映射）。
fm_block() {
  awk -v key="$2" '
    NR==1 { next }
    $0=="---" { exit }
    index($0, key ":")==1 { inb=1; next }
    inb && /^[A-Za-z_]+:/ { exit }
    inb { print }
  ' "$1"
}

# 解析 refs 列表项（支持行内数组与块列表两种写法），每行一项。
fm_refs_items() {
  awk '
    NR==1 { next }
    $0=="---" { exit }
    index($0, "refs:")==1 {
      line=substr($0, length("refs:")+1)
      sub(/^[ \t]+/, "", line)
      if (line ~ /^\[/) {
        sub(/^\[/, "", line); sub(/\]$/, "", line)
        n=split(line, arr, ",")
        for (i=1; i<=n; i++) {
          gsub(/^[ \t"]+/, "", arr[i]); gsub(/[ \t"]+$/, "", arr[i])
          if (arr[i] != "") print arr[i]
        }
        inline=1
        next
      }
      inb=1
      next
    }
    inb && /^[A-Za-z_]+:/ { exit }
    inb {
      line=$0
      sub(/^[ \t]*-[ \t]*/, "", line)
      gsub(/^[ \t"]+/, "", line); gsub(/[ \t"]+$/, "", line)
      if (line != "") print line
    }
  ' "$1"
}

# 判断嵌套映射是否含指定子键。
fm_has_nested_key() {
  awk -v pkey="$2" -v ckey="$3" '
    NR==1 { next }
    $0=="---" { exit }
    index($0, pkey ":")==1 { inb=1; next }
    inb && /^[A-Za-z_]+:/ { exit }
    inb && $0 ~ ("^[ \t]+" ckey ":") { found=1; exit }
    END { exit(found ? 0 : 1) }
  ' "$1"
}

validate_file() {
  local file="$1" base dir mvp_dir req_dir reqs_dir
  base="${file##*/}"

  if [[ "$base" == spec-asd-* ]]; then
    error "${base}: 旧前缀 FUNCTION- 与 spec-asd 旧前缀已退役，功能规约文件名应为 FSD-{IDEA-ID}-{N}-<归属标签>.md"
    return
  fi

  if [[ ! "$base" =~ ^FSD-(.+)-([1-9][0-9]*)-(.+)\.md$ ]]; then
    error "${base}: 文件名应为 FSD-{IDEA-ID}-{N}-<归属标签>.md；归属标签按当前可读 APP/MS 实体动态派生"
    return
  fi
  local idea="${BASH_REMATCH[1]}" phase="${BASH_REMATCH[2]}" label="${BASH_REMATCH[3]%.md}"
  if [[ ! "$label" =~ ^[A-Za-z0-9_-]+$ ]]; then
    error "${base}: 归属标签仅允许 [A-Za-z0-9_-]，实际 ${label}"
    return
  fi
  ensure_fsd_labels || return
  grep -Fqx -- "$label" "$FSD_LABELS_FILE" || {
    error "${base}: 归属标签 ${label} 不在当前 APP/MS 派生列表"
    return
  }

  if [[ ! -r "$file" ]]; then
    error "${base}: 无法读取文件: ${file}"
    return
  fi
  if [[ "$(head -n 1 "$file")" != '---' ]]; then
    error "${base}: frontmatter 未闭合或不存在"
    return
  fi

  local fm_id fm_parent scope_block scope_raw
  fm_id="$(fm_value "$file" id)"
  fm_parent="$(fm_value "$file" parent)"
  scope_block="$(fm_block "$file" scope)"
  scope_raw="$(fm_raw "$file" scope)"

  if [[ -z "$fm_id" ]]; then
    error "${base}: 缺少 frontmatter 字段: id"
  elif [[ "$fm_id" != "${base%.md}" ]]; then
    error "${base}: id 与文件名不一致，期望 ${base%.md}，实际 ${fm_id}"
  fi

  dir="$(dirname "$file")"
  mvp_dir="$(dirname "$dir")"
  req_dir="$(dirname "$mvp_dir")"
  reqs_dir="$(dirname "$req_dir")"
  if [[ "${dir##*/}" != 'fsds' || "${reqs_dir##*/}" != 'requirements' ]]; then
    error "${base}: 落点目录应为 requirements/REQUIREMENT-{IDEA-ID}/MVP-{N}/fsds/"
  fi
  if [[ "${mvp_dir##*/}" != "MVP-${phase}" ]]; then
    error "${base}: 落点目录 MVP-{N} 与文件名 N 不一致，应为 MVP-${phase}"
  fi
  if [[ "${req_dir##*/}" != "REQUIREMENT-${idea}" ]]; then
    error "${base}: 落点目录 REQUIREMENT-{IDEA-ID} 与文件名不一致，应为 REQUIREMENT-${idea}"
  fi

  if [[ -z "$fm_parent" ]]; then
    error "${base}: 缺少 frontmatter 字段: parent"
  elif [[ "$fm_parent" != "ASD-${idea}-${phase}" ]]; then
    error "${base}: parent 应为 ASD-${idea}-${phase}，实际 ${fm_parent}"
  fi

  local ref_count=0 ref_item ref_base
  while IFS= read -r ref_item; do
    [[ -n "$ref_item" ]] || continue
    ref_count=$((ref_count + 1))
    ref_base="${ref_item##*/}"
    if [[ ! "$ref_base" =~ ^PRD-.+\.md$ ]]; then
      error "${base}: refs 只应包含 PRD 路径，实际 ${ref_item}"
    fi
  done <<<"$(fm_refs_items "$file")"
  if [[ "$ref_count" -eq 0 ]]; then
    error "${base}: refs 应包含至少一条 PRD 路径"
  fi

  if [[ -z "$scope_block" && -z "$scope_raw" ]]; then
    error "${base}: 缺少 frontmatter 字段: scope"
  else
    local key
    for key in fr uc br ex; do
      if ! fm_has_nested_key "$file" scope "$key" && ! grep -q "$key" <<<"$scope_raw"; then
        error "${base}: scope 缺少 ${key} 键"
      fi
    done
  fi
}

FILES=()
case "${KNOWLEDGE_TYPE:-application}" in
  application|system)
    if [[ -n "$TARGET_FILE" ]]; then
      if [[ -f "$TARGET_FILE" || -L "$TARGET_FILE" ]]; then FILES=("$TARGET_FILE"); else error "指定文件不存在: ${TARGET_FILE}"; fi
    elif [[ ! -d "$REQUIREMENTS_DIR" ]]; then
      warn "requirements/ 目录不存在: ${REQUIREMENTS_DIR}"
    else
      mapfile -d '' -t FILES < <(find "$REQUIREMENTS_DIR" \( -type f -o -type l \) -name 'FSD-*.md' -print0)
      if ! wait "$!"; then error "无法完整扫描目录: ${REQUIREMENTS_DIR}"; fi
      [[ ${#FILES[@]} -gt 0 ]] || warn '未找到 FSD 文档'
      mapfile -d '' -t LEGACY < <(find "$REQUIREMENTS_DIR" \( -type f -o -type l \) \( -name 'FUNCTION-*.md' -o -name 'spec-asd-*.md' \) -print0)
      for legacy in "${LEGACY[@]}"; do
        error "${legacy##*/}: 旧前缀 FUNCTION-/spec-asd- 已退役，功能规约文件名应为 FSD-{IDEA-ID}-{N}-<归属标签>.md"
      done
    fi
    ;;
  *)
    error "不支持在 ${KNOWLEDGE_TYPE:-} 库写 FSD 功能规约"
    ;;
esac

for file in "${FILES[@]}"; do validate_file "$file"; done

printf '\n=== 校验结果 ===\n错误: %s  警告: %s\n' "$ERRORS" "$WARNINGS"
if [[ "$ERRORS" -gt 0 || ( "$STRICT" -eq 1 && "$WARNINGS" -gt 0 ) ]]; then
  printf '校验失败，请处理以上错误或严格模式警告。\n'
  exit 1
elif [[ "$WARNINGS" -gt 0 ]]; then
  printf '结构检查完成，存在警告；处理后请用 --strict 复核。\n'
else
  success '校验通过（仅上述结构检查范围）。'
fi
