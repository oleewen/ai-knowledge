#!/usr/bin/env bash
#
# bootstrap.sh — SDX 知识库初始化引导脚本
#
# 职责：
#   无需预先克隆 ai-knowledge：克隆到临时目录后，按 --components 执行
#   kb-install（知识库初始化）和/或 agent-install（Agent 安装）。
#
# 依赖：Bash 5+、Git、网络连接（可访问 GitHub；本地 GIT_REPO_URL 路径时可免网）
#
# 用法：
#   # 交互模式（推荐）
#   bash bootstrap.sh
#
#   # 全参数模式（both）
#   bash bootstrap.sh --doc-target ~/workspace/my-app/docs --agents=cursor,kiro
#
#   # 仅 Agent（任意目录 / curl）
#   bash bootstrap.sh --components=agent --agents=cursor --agent-scope=home
#
#   # curl | bash
#   curl -sL https://raw.githubusercontent.com/oleewen/ai-knowledge/main/bootstrap.sh | bash -s -- --doc-target ~/workspace/my-app/docs --agents=cursor,trae
#
# 参数：
#   --components=docs|agent|both  装机范围（默认 both）
#   --meta PATH                复用已有元库；不指定时，docs/both 将元库保留在 WORK_SPACE/ai-knowledge
#                             该目录已存在则停止，要求显式 --meta；agent-only 仍用临时克隆
#   --doc-target PATH          目标工程文档目录（components 含 docs 时必填或交互询问；仍兼容 --doc-target=PATH）
#   --agents=LIST              要安装的 Agent，/ 或 , 分隔（components 含 agent 时；缺省交互询问，默认 cursor）
#   --agent-scope=home|project Agent 安装位置（默认 home=$HOME；project 需 --doc-target 以推导工程根）
#
# 配置项（GIT_REPO_URL/GIT_REF）：foundation lib/docsconfig.sh（经 docs-core.sh 聚合）
#
set -euo pipefail

# =============================================================================
# § 1  预载共享配置（仅从已克隆仓库运行时）
# =============================================================================

_BOOTSTRAP_SCRIPT_DIR=''
if [[ -n "${BASH_SOURCE[0]:-}" && "${BASH_SOURCE[0]}" != '-' ]]; then
  _BOOTSTRAP_SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)" || true
fi
if [[ -n "$_BOOTSTRAP_SCRIPT_DIR" ]]; then
  if [[ -f "${_BOOTSTRAP_SCRIPT_DIR}/agent/modules/core/foundation/scripts/docs-core.sh" ]]; then
    # shellcheck source=/dev/null
    source "${_BOOTSTRAP_SCRIPT_DIR}/agent/modules/core/foundation/scripts/docs-core.sh"
  elif [[ -f "${_BOOTSTRAP_SCRIPT_DIR}/agent/scripts/docs-core.sh" ]]; then
    # shellcheck source=/dev/null
    source "${_BOOTSTRAP_SCRIPT_DIR}/agent/scripts/docs-core.sh"
  fi
fi
if [[ -n "$_BOOTSTRAP_SCRIPT_DIR" && -f "${_BOOTSTRAP_SCRIPT_DIR}/agent/skills/agent-install/scripts/agent-config.sh" ]]; then
  # shellcheck source=/dev/null
  source "${_BOOTSTRAP_SCRIPT_DIR}/agent/skills/agent-install/scripts/agent-config.sh"
fi

if ! declare -F require_bash5 >/dev/null 2>&1; then
  require_bash5() {
    if (( BASH_VERSINFO[0] < 5 )); then
      printf '[FATAL] 需要 Bash %s+，当前版本: %s\n' 5 "$BASH_VERSION" >&2
      exit 1
    fi
  }
fi
if ! declare -F docsconfig_bootstrap_get_repo_url >/dev/null 2>&1; then
  _GIT_REPO_URL_FALLBACK='https://github.com/oleewen/ai-knowledge.git'
  _GIT_DEFAULT_REF_FALLBACK='HEAD'
  docsconfig_bootstrap_get_repo_url() {
    printf '%s' "${GIT_REPO_URL:-$_GIT_REPO_URL_FALLBACK}"
  }
  docsconfig_bootstrap_get_ref() {
    printf '%s' "${GIT_REF:-$_GIT_DEFAULT_REF_FALLBACK}"
  }
  docsconfig_bootstrap_get_tmpdir() {
    local tmpdir="${TMPDIR:-/tmp}"
    [[ -d "$tmpdir" ]] || tmpdir='/tmp'
    printf '%s' "$tmpdir"
  }
  docsconfig_bootstrap_gen_clone_dir() {
    printf '%s/ai-knowledge-%s' "${1:?tmpdir}" "$$"
  }
fi

# =============================================================================
# § 2  运行时状态
# =============================================================================

BS_CLONE_DIR=''
BS_META=''           # --meta：复用已有元库，不清理
BS_SOURCE_TEMP=0     # 仅清理本次临时克隆
BS_COMPONENTS='both'  # --components: docs | agent | both
BS_DOC_TARGET=''      # --doc-target
BS_AGENTS=''          # --agents（规范化后逗号分隔）
BS_AGENT_SCOPE='home' # --agent-scope: home | project
BS_AGENT_TARGET=''
BS_WORKSPACE=''
BS_PACKAGES=''
BS_PACKAGES_FILE=''
BS_BOOTSTRAP_PREVIEW=0

bs_want_docs() {
  case "$BS_COMPONENTS" in
    docs|both) return 0 ;;
    *) return 1 ;;
  esac
}

bs_want_agent() {
  case "$BS_COMPONENTS" in
    agent|both) return 0 ;;
    *) return 1 ;;
  esac
}
if declare -p SUPPORTED_AGENTS >/dev/null 2>&1; then
  BS_AGENT_CHOICES=("${SUPPORTED_AGENTS[@]}" all)
else
  readonly -a BS_AGENT_CHOICES=(cursor trae claude kiro codex all)
fi

if ! declare -F log >/dev/null 2>&1; then
  log()   { printf '%s\n'       "$*" >&2; }
  info()  { printf '[INFO]  %s\n' "$*" >&2; }
  error() { printf '[ERROR] %s\n' "$*" >&2; exit 1; }
fi

bs_require_value() {
  local flag="${1:?flag}"
  local value="${2-}"
  [[ -n "$value" ]] || error "缺少 ${flag} 值"
}

bs_unknown_arg() {
  local arg="${1:?arg}"
  error "未知参数: ${arg}（使用 -h 查看帮助）"
}

# =============================================================================
# § 4  环境检查（Bash 版本见 docs-core.sh 之 require_bash5；预载失败时 §1 回退已定义）
# =============================================================================

bs_check_deps() {
  command -v git >/dev/null 2>&1 || error "未找到 git 命令，请先安装 Git"
}

bs_python() {
  if [[ -n "${KNOWLEDGE_PYTHON:-}" && -x "${KNOWLEDGE_PYTHON}" ]]; then
    printf '%s\n' "${KNOWLEDGE_PYTHON}"
    return 0
  fi
  local venv=""
  if [[ -n "${_BOOTSTRAP_SCRIPT_DIR:-}" && -x "${_BOOTSTRAP_SCRIPT_DIR}/.venv/bin/python" ]]; then
    venv="${_BOOTSTRAP_SCRIPT_DIR}/.venv/bin/python"
  elif [[ -x "${PWD}/.venv/bin/python" ]]; then
    venv="${PWD}/.venv/bin/python"
  fi
  if [[ -n "$venv" ]]; then
    printf '%s\n' "$venv"
    return 0
  fi
  resolve_python3
}

# =============================================================================
# § 5  Git
# =============================================================================

bs_sync_local_worktree() {
  local src="$1" dest="$2" item probe
  # 同卷 APFS 优先 clonefile，失败再回退 rsync / cp。
  if command -v ditto >/dev/null 2>&1; then
    probe="$(mktemp "${TMPDIR:-/tmp}/bs-clone.XXXXXX")"
    if ditto --clone "$probe" "${probe}.clone" >/dev/null 2>&1; then
      rm -f "$probe" "${probe}.clone"
      while IFS= read -r -d '' item; do
        ditto --clone "$item" "$dest/$(basename "$item")" || return 1
      done < <(find "$src" -mindepth 1 -maxdepth 1 ! -name .git -print0)
      return 0
    fi
    rm -f "$probe" "${probe}.clone"
  fi
  if command -v rsync >/dev/null 2>&1; then
    rsync -a --delete --exclude '.git' "${src%/}/" "${dest}/"
    return
  fi
  while IFS= read -r -d '' item; do
    cp -R "$item" "$dest/" || return 1
  done < <(find "$src" -mindepth 1 -maxdepth 1 ! -name .git -print0)
}

bs_clone_repo() {
  local repo_url="$1" ref="$2" dest_dir="$3"

  [[ ! -e "$dest_dir" && ! -L "$dest_dir" ]] || error "来源目标已存在，拒绝覆盖: $dest_dir"
  BS_SOURCE_TEMP=1

  # 本地路径：镜像工作区（含未提交文件），便于本仓测与本地 GIT_REPO_URL
  if [[ -d "$repo_url" ]]; then
    info "同步本地仓库工作区: $repo_url → $dest_dir"
    # 保留 Git remote / HEAD，供 knowledge 安装登记与后续升级追溯。
    git clone --local --no-checkout "$repo_url" "$dest_dir" || error "本地克隆失败: $repo_url"
    git -C "$dest_dir" read-tree HEAD || error "无法建立元库索引: $dest_dir"
    bs_sync_local_worktree "$repo_url" "$dest_dir" || error "本地同步失败: $repo_url"
    return 0
  fi

  info "克隆仓库: $repo_url → $dest_dir"

  if [[ "$ref" == 'HEAD' || -z "$ref" ]]; then
    git clone --depth 1 "$repo_url" "$dest_dir" \
      || error "克隆失败: $repo_url"
  else
    info "  分支/标签: $ref"
    git clone --depth 1 --single-branch -b "$ref" "$repo_url" "$dest_dir" \
      || error "克隆失败: $repo_url (ref: $ref)"
  fi
}

bs_cleanup() {
  if [[ "$BS_SOURCE_TEMP" == 1 && -n "$BS_CLONE_DIR" && -d "$BS_CLONE_DIR" ]]; then
    info "清理临时目录: $BS_CLONE_DIR"
    rm -rf "$BS_CLONE_DIR"
  fi
}

bs_docs_core_path() {
  local root="${1:?}"
  if [[ -f "$root/agent/modules/core/foundation/scripts/docs-core.sh" ]]; then
    printf '%s\n' "$root/agent/modules/core/foundation/scripts/docs-core.sh"
  elif [[ -f "$root/agent/scripts/docs-core.sh" ]]; then
    printf '%s\n' "$root/agent/scripts/docs-core.sh"
  else
    return 1
  fi
}

# knowledge-links 的元库来源须留在 WORK_SPACE 内，不能指向退出即删的临时树。
bs_retain_docs_source() {
  local workspace="$BS_WORKSPACE" destination
  if [[ -z "$workspace" ]]; then
    workspace="$(
      source "$(bs_docs_core_path "$BS_CLONE_DIR")"
      rd='' dd='' ar='' kt='' ad='' root='' dir=''
      cfg="$(dirname "$BS_DOC_TARGET")/.docsconfig"
      if [[ -f "$cfg" ]]; then
        docsconfig_read_into "$cfg" rd dd ar kt ad
      fi
      docsconfig_fill_agent_fields root dir "$ar" "$ad" "$HOME" || exit 1
      docsconfig_load_workspace_abs "$root" "$dir"
    )" || error '无法确定知识库 WORK_SPACE，请先 /agent-install 或指定 --meta'
  fi
  workspace="$(
    source "$(bs_docs_core_path "$BS_CLONE_DIR")"
    abs_path "${workspace/#\~/$HOME}"
  )"
  destination="${workspace%/}/ai-knowledge"
  [[ ! -e "$destination" && ! -L "$destination" ]] \
    || error "元库目标已存在: ${destination}；请用 --meta PATH 显式选择已有元库"
  mkdir -p "$workspace"
  mv "$BS_CLONE_DIR" "$destination" || error "无法保留元库: $destination"
  BS_CLONE_DIR="$destination"
  BS_SOURCE_TEMP=0
  info "保留元库（后续更新来源）: $BS_CLONE_DIR"
}

# =============================================================================
# § 6  参数解析
# =============================================================================

bs_usage() {
  cat >&2 <<'EOF'
用法
  bootstrap.sh [选项]

选项
  --components=docs|agent|both  装机范围（默认 both）
                             docs  → 仅 kb-install
                             agent → 仅 agent-install
                             both  → 先 agent-install，再 kb-install
  --meta PATH                复用已有元库，不克隆、不清理；须位于完整元库根目录
                             未指定时 docs/both 保留元库到 WORK_SPACE/ai-knowledge
                             目标已存在则停止，要求显式 --meta；agent-only 使用临时克隆
  --doc-target PATH          目标工程文档目录（components 含 docs 时必填，或交互询问；
                             agent-scope=project 时亦需，用于推导工程根；仍兼容 --doc-target=PATH）
  --agents=LIST              要安装的 Agent，支持 / 或 , 分隔
EOF
  (
    printf '                             合法值：'
    IFS=' '
    printf '%s' "${BS_AGENT_CHOICES[*]}"
    printf '\n'
  ) >&2
  cat >&2 <<'EOF'
                             （components 含 agent 且缺省时交互询问，默认 cursor）
  --agent-scope=home|project Agent 安装位置（默认 home）
                             home    → 安装到 $HOME
                             project → 安装到 dirname(--doc-target)
  --workspace PATH           Agent 配置使用的工作区目录
                             home    → 默认 $HOME/workspaces
                             project → 默认 dirname(--doc-target) 的父目录
  --packages LIST            Agent 包选择（逗号分隔）；传递给 agent-install
  --packages-file PATH       固定 Agent 预览计划；传递给 agent-install 执行
  --preview                  只预览 Agent 安装，不写入
  -h, --help                 显示此帮助

环境变量
  GIT_REPO_URL   覆盖元库 Git 地址（可为本地路径）
  GIT_REF        覆盖克隆分支/标签

示例
  # 交互模式
  bash bootstrap.sh

  # both
  bash bootstrap.sh --doc-target ~/workspace/my-app/docs --agents=cursor,kiro

  # 仅 Agent（任意目录）
  bash bootstrap.sh --components=agent --agents=cursor --agent-scope=home

  # curl | bash
  curl -sL https://raw.githubusercontent.com/oleewen/ai-knowledge/main/bootstrap.sh \
    | bash -s -- --doc-target ~/workspace/my-app/docs --agents=cursor,kiro
EOF
}

bs_normalize_agents() {
  local raw="${1:-}"
  raw="$(printf '%s' "$raw" | tr '/' ',')"
  if declare -f agents_normalize >/dev/null; then
    agents_normalize "$raw"
  else
    printf '%s' "$raw" | tr -s ',' | sed 's/^,//;s/,$//'
  fi
}

bs_validate_agents() {
  local agents_csv="${1:-}" agent
  if declare -f agents_validate >/dev/null; then
    IFS=',' read -ra parts <<< "$agents_csv"
    for agent in "${parts[@]}"; do
      agent="${agent// /}"
      [[ -z "$agent" ]] && continue
      agents_validate "$agent" || error "无效 agent: ${agent}"
    done
    return 0
  fi
  local ok v legal
  legal="$(IFS=' '; printf '%s' "${BS_AGENT_CHOICES[*]}")"
  IFS=',' read -ra parts <<< "$agents_csv"
  for agent in "${parts[@]}"; do
    agent="${agent// /}"
    [[ -z "$agent" ]] && continue
    ok=0
    for v in "${BS_AGENT_CHOICES[@]}"; do
      [[ "$agent" == "$v" ]] && { ok=1; break; }
    done
    [[ $ok -eq 1 ]] || error "无效 agent: ${agent}（合法值：${legal}）"
  done
}

bs_parse_args() {
  while (( $# > 0 )); do
    case "$1" in
      --components=*)
        BS_COMPONENTS="${1#*=}"
        shift
        ;;
      --components)
        shift
        bs_require_value "--components" "${1:-}"
        BS_COMPONENTS="$1"
        shift
        ;;
      --meta=*)
        BS_META="${1#*=}"
        bs_require_value "--meta" "$BS_META"
        shift
        ;;
      --meta)
        shift
        bs_require_value "--meta" "${1:-}"
        BS_META="$1"
        shift
        ;;
      --doc-target=*)
        BS_DOC_TARGET="${1#*=}"
        shift
        ;;
      --doc-target)
        shift
        bs_require_value "--doc-target" "${1:-}"
        BS_DOC_TARGET="$1"
        shift
        ;;
      --agents=*)
        BS_AGENTS="$(bs_normalize_agents "${1#*=}")"
        shift
        ;;
      --agents)
        shift
        bs_require_value "--agents" "${1:-}"
        BS_AGENTS="$(bs_normalize_agents "$1")"
        shift
        ;;
      --agent-scope=*)
        BS_AGENT_SCOPE="${1#*=}"
        shift
        ;;
      --agent-scope)
        shift
        bs_require_value "--agent-scope" "${1:-}"
        BS_AGENT_SCOPE="$1"
        shift
        ;;
      --workspace=*)
        BS_WORKSPACE="${1#*=}"
        shift
        ;;
      --workspace)
        shift
        bs_require_value "--workspace" "${1:-}"
        BS_WORKSPACE="$1"
        shift
        ;;
      --packages=*)
        BS_PACKAGES="${1#*=}"
        shift
        ;;
      --packages)
        shift
        bs_require_value "--packages" "${1:-}"
        BS_PACKAGES="$1"
        shift
        ;;
      --packages-file=*)
        BS_PACKAGES_FILE="${1#*=}"
        shift
        ;;
      --packages-file)
        shift
        bs_require_value "--packages-file" "${1:-}"
        BS_PACKAGES_FILE="$1"
        shift
        ;;
      --preview)
        BS_BOOTSTRAP_PREVIEW=1
        shift
        ;;
      -h|--help)
        bs_usage
        exit 0
        ;;
      *)
        bs_unknown_arg "$1"
        ;;
    esac
  done

  case "$BS_COMPONENTS" in
    docs|agent|both) ;;
    *) error "无效 --components: ${BS_COMPONENTS}（合法值：docs agent both）" ;;
  esac

  # 校验 --agent-scope
  case "$BS_AGENT_SCOPE" in
    home|project) ;;
    *) error "无效 --agent-scope: ${BS_AGENT_SCOPE}（合法值：home project）" ;;
  esac

  # 若已传 --agents，立即校验
  [[ -z "$BS_AGENTS" ]] || bs_validate_agents "$BS_AGENTS"
}

# =============================================================================
# § 6.5  交互询问（仅对缺失参数，非交互环境直接报错）
# =============================================================================

# 检测是否为交互环境（stdin 为 tty）
bs_is_interactive() {
  [[ -t 0 ]]
}

# 询问目标工程文档目录（循环直到父目录存在）
bs_prompt_doc_target() {
  local input parent
  while true; do
    printf '请输入目标工程文档目录（如 ~/workspace/my-app/docs）：' >&2
    IFS= read -r input || error "读取输入失败"
    input="${input/#\~/$HOME}"
    parent="$(dirname "$input")"
    if [[ -d "$parent" ]]; then
      BS_DOC_TARGET="$input"
      return 0
    else
      log "父目录不存在：$parent，请重新输入。"
    fi
  done
}

# 询问要安装的 agent（展示编号列表，支持编号或名称输入）
bs_prompt_agents() {
  local -a agent_list=("${BS_AGENT_CHOICES[@]}")
  log ''
  log '请选择要安装的 Agent（输入编号，多选用 / 或 , 分隔，直接回车选 1）：'
  local i
  for (( i=0; i<${#agent_list[@]}; i++ )); do
    printf '  %d) %s\n' $(( i+1 )) "${agent_list[$i]}" >&2
  done
  printf '选择：' >&2

  local input
  IFS= read -r input || error "读取输入失败"
  [[ -z "$input" ]] && input='1'

  local normalized
  normalized="$(printf '%s' "$input" | tr '/' ',')"
  local -a parts result_parts=()
  IFS=',' read -ra parts <<< "$normalized"
  for part in "${parts[@]}"; do
    part="${part// /}"
    [[ -z "$part" ]] && continue
    if [[ "$part" =~ ^[0-9]+$ ]]; then
      local idx=$(( part - 1 ))
      if (( idx >= 0 && idx < ${#agent_list[@]} )); then
        result_parts+=("${agent_list[$idx]}")
      else
        error "无效编号: ${part}（合法范围 1-${#agent_list[@]}）"
      fi
    else
      result_parts+=("$part")
    fi
  done

  local _ifs=$IFS
  IFS=','
  BS_AGENTS="${result_parts[*]}"
  IFS=$_ifs
  bs_validate_agents "$BS_AGENTS"
}

# 推导 agent-target
bs_resolve_agent_target() {
  case "$BS_AGENT_SCOPE" in
    home)
      [[ -n "${HOME:-}" ]] || error "需要 HOME 环境变量"
      BS_AGENT_TARGET="$HOME"
      ;;
    project)
      [[ -n "$BS_DOC_TARGET" ]] \
        || error "agent-scope=project 需要 --doc-target（用于 dirname 推导工程根）；或改用 --agent-scope=home"
      BS_AGENT_TARGET="$(dirname "$BS_DOC_TARGET")"
      ;;
  esac
}

bs_resolve_agent_workspace() {
  if [[ -n "$BS_WORKSPACE" ]]; then
    BS_WORKSPACE="${BS_WORKSPACE/#\~/$HOME}"
    return 0
  fi

  case "$BS_AGENT_SCOPE" in
    home)
      [[ -n "${HOME:-}" ]] || error "需要 HOME 环境变量"
      BS_WORKSPACE="$HOME/workspaces"
      ;;
    project)
      BS_WORKSPACE="$(dirname "$(dirname "$BS_DOC_TARGET")")"
      ;;
  esac
}

# 展示汇总并请求确认
bs_confirm_plan() {
  local step=1
  log ''
  log '=========================================='
  log '即将执行以下操作：'
  if bs_want_agent; then
    log "  ${step}. agent-install --agents=${BS_AGENTS} --target ${BS_AGENT_TARGET} --workspace ${BS_WORKSPACE} --packages ${BS_PACKAGES:-<legacy>}"
    step=$((step + 1))
  fi
  if bs_want_docs; then
    log "  ${step}. kb-install  --target ${BS_DOC_TARGET}"
  fi
  if [[ -n "$BS_META" ]]; then
    log "  元库: ${BS_META}（复用）"
  elif bs_want_docs; then
    log '  元库: 保留在 WORK_SPACE/ai-knowledge；已有目录不覆盖'
  fi
  log "  components: ${BS_COMPONENTS}"
  log '=========================================='
  printf '确认执行？[Y/n]：' >&2
  local ans
  IFS= read -r ans || ans='y'
  case "$ans" in
    n|N) log '已取消。'; exit 0 ;;
  esac
}

# 收集所有缺失参数（交互或报错）
bs_collect_params() {
  # doc-target：docs 需要；或 agent + project 需要
  local need_doc_target=0
  if bs_want_docs; then
    need_doc_target=1
  elif bs_want_agent && [[ "$BS_AGENT_SCOPE" == 'project' ]]; then
    need_doc_target=1
  fi

  if (( need_doc_target == 1 )); then
    if [[ -z "$BS_DOC_TARGET" ]]; then
      if bs_is_interactive; then
        bs_prompt_doc_target
      else
        error "非交互环境：请通过 --doc-target PATH 指定目标工程文档目录（仍兼容 --doc-target=PATH）"
      fi
    else
      local parent
      BS_DOC_TARGET="${BS_DOC_TARGET/#\~/$HOME}"
      parent="$(dirname "$BS_DOC_TARGET")"
      [[ -d "$parent" ]] || error "父目录不存在：$parent"
    fi
  fi

  # agents
  if bs_want_agent; then
    if [[ -z "$BS_AGENTS" ]]; then
      if bs_is_interactive; then
        bs_prompt_agents
      else
        error "非交互环境：请通过 --agents=LIST 指定要安装的 Agent（$(IFS=' '; printf '%s' "${BS_AGENT_CHOICES[*]}")）"
      fi
    fi
    bs_resolve_agent_target
    bs_resolve_agent_workspace
  fi

  # 汇总确认（仅交互环境）
  if bs_is_interactive; then
    bs_confirm_plan
  fi
}

# =============================================================================
# § 7  主流程
# =============================================================================

bs_run_docs_install() {
  local kb_install="${1:?kb_install}"
  log ''
  info '>>> 执行 kb-install...'
  if [[ ! -f "${HOME:-}/.agents/configs" && ! -d "${HOME:-}/.agents" ]]; then
    error '请先 /agent-install 或修正 Agent 前置'
  fi
  PYTHONDONTWRITEBYTECODE=1 "$(bs_python)" - "$kb_install" "$BS_CLONE_DIR" "$BS_DOC_TARGET" "$BS_WORKSPACE" "${HOME:-}" <<'PY' \
    || { printf '%s\n' '部分完成：Agent 安装已保留；知识库初始化失败，可重试 docs 阶段' >&2; exit 1; }
import sys
from pathlib import Path

script, source, doc_target, workspace, home = sys.argv[1:6]
agent_root = Path(script).resolve().parents[3]
sys.path.insert(0, str(agent_root))
from modules.platform.distribution import installation

doc_path = Path(doc_target).expanduser()
repo = doc_path.parent
doc_dir = doc_path.name or "docs"
identity = repo.name or "library"
path_config = {
    "repo_dir": repo.name or ".",
    "doc_dir": doc_dir,
    "agent_root": str(Path(home) if home else Path.home()),
    "agent_dir": ".agents",
}
kwargs = {
    "identity": identity,
    "layer": "application",
    "source": source,
    "path_config": path_config,
}
plan = installation.preview_seed_library(repo, **kwargs)
digest = installation.approval_digest(plan)
installation.seed_library(repo, approve=digest, **kwargs)
links = repo / doc_dir / "knowledge-links.yaml"
if links.is_file() and workspace:
    text = links.read_text(encoding="utf-8")
    meta = Path(source).resolve()
    workspace_path = Path(workspace).expanduser().resolve()
    try:
        relative = meta.relative_to(workspace_path).as_posix()
        replacement = "${WORK_SPACE}/" + relative
    except ValueError:
        replacement = str(meta)
    text = text.replace("${WORK_SPACE}/ai-knowledge", replacement)
    links.write_text(text, encoding="utf-8")
print("完成：kb-install", repo)
PY
}

bs_verify_existing_ownership() {
  local store="${BS_AGENT_TARGET:-${HOME:-}}/.agents"
  local ownership="$store/.agent-install/ownership.json"
  [[ -f "$ownership" ]] || return 0
  [[ -n "${BS_PACKAGES:-}" ]] || return 0
  PYTHONDONTWRITEBYTECODE=1 "$(bs_python)" - "$ownership" "$BS_CLONE_DIR" "$BS_PACKAGES" "$store" <<'PY'
import hashlib, json, sys
from pathlib import Path
ownership, catalog, names_raw, store = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4])
names = [x.strip() for x in names_raw.split(',') if x.strip()]
data = json.loads(ownership.read_text(encoding='utf-8'))
installed = {str(p.get('name')): p for p in data.get('packages', [])}
if not names or any(name not in installed for name in names):
    raise SystemExit('既有安装归属与本次包选择不一致')
# Reuse canonical artifact digest rules from distribution/install_plan.py.
dist = None
for parent in Path(__file__).resolve().parents:
    c = parent / 'modules/platform/distribution/src'
    if (c / 'install_plan.py').is_file():
        dist = c
        break
if dist is None:
    raise SystemExit('缺少公共安装计划模块')
sys.path.insert(0, str(dist))
from install_plan import InstallPlanError, artifact_digest
for name in names:
    entry = installed[name]
    expected = str(entry.get('artifact_digest') or '')
    manifest_digest = str(entry.get('manifest_digest') or '')
    source = str(entry.get('source') or '')
    if not expected or not manifest_digest or not source:
        raise SystemExit(f'既有安装归属缺少来源、清单摘要或制品摘要: {name}')
    src = Path(source)
    if not src.is_dir():
        raise SystemExit(f'既有安装来源缺失: {name}')
    try:
        actual = artifact_digest(Path(catalog), manifest_digest, name)
    except InstallPlanError as exc:
        raise SystemExit(f'既有安装制品摘要不一致: {name}: {exc}')
    if actual != expected:
        raise SystemExit(f'既有安装制品摘要与归属记录不一致: {name}')
PY
}

bs_run_agent_install() {
  local agent_install="${1:?agent_install}"
  bs_verify_existing_ownership
  log ''
  info '>>> 执行 agent-install.sh...'
  local -a args=(--meta "$BS_CLONE_DIR" --agents="$BS_AGENTS" --target "$BS_AGENT_TARGET" --workspace "$BS_WORKSPACE")
  if [[ -n "${BS_PACKAGES:-}" ]]; then
    args+=(--packages "$BS_PACKAGES")
  elif [[ "${BS_BOOTSTRAP_PREVIEW:-0}" == 1 ]]; then
    info "旧分类未提供包映射；请用 --packages 指定实际包"
  fi
  [[ -n "${BS_PACKAGES_FILE:-}" ]] && args+=(--packages-file "$BS_PACKAGES_FILE")
  [[ "${BS_BOOTSTRAP_PREVIEW:-0}" == 1 ]] && args+=(--dry-run)
  "${BASH:-$(command -v bash)}" "$agent_install" "${args[@]}" \
    || error "agent-install 执行失败"
}

bs_main() {
  require_bash5
  bs_check_deps

  bs_parse_args "$@"
  bs_collect_params
  if [[ "${BS_BOOTSTRAP_PREVIEW:-0}" == 1 ]]; then
    # Preview is strictly read-only; do not proceed to docs writes.
    BS_COMPONENTS='agent'
  fi

  local repo_url ref tmpdir
  repo_url="$(docsconfig_bootstrap_get_repo_url)"
  ref="$(docsconfig_bootstrap_get_ref)"
  tmpdir="$(docsconfig_bootstrap_get_tmpdir)"

  trap bs_cleanup EXIT

  log ''
  log '=========================================='
  log 'bootstrap'
  info "仓库:        $repo_url"
  info "引用:        $ref"
  info "components:  $BS_COMPONENTS"
  if bs_want_docs; then
    info "文档目录:    $BS_DOC_TARGET"
  fi
  if bs_want_agent; then
    info "Agents:      $BS_AGENTS"
    info "Agent 安装:  $BS_AGENT_TARGET"
    info "工作区:      $BS_WORKSPACE"
  fi
  log '=========================================='
  log ''

  if [[ -n "$BS_META" ]]; then
    BS_META="${BS_META/#\~/$HOME}"
    [[ -d "$BS_META" ]] || error "--meta 目录不存在: $BS_META"
    BS_CLONE_DIR="$(cd "$BS_META" && pwd -P)"
    info "复用元库: $BS_CLONE_DIR"
  else
    if bs_want_docs && [[ -n "$BS_WORKSPACE" ]]; then
      local existing_meta="${BS_WORKSPACE%/}/ai-knowledge"
      [[ ! -e "$existing_meta" && ! -L "$existing_meta" ]] \
        || error "元库目标已存在: ${existing_meta}；请用 --meta PATH 显式选择已有元库"
    fi
    BS_CLONE_DIR="$(docsconfig_bootstrap_gen_clone_dir "$tmpdir")"
    bs_clone_repo "$repo_url" "$ref" "$BS_CLONE_DIR"
    if bs_want_docs; then
      bs_retain_docs_source
    fi
  fi

  local docs_install="${BS_CLONE_DIR}/agent/skills/kb-install/scripts/install.py"
  local agent_install="${BS_CLONE_DIR}/agent/skills/agent-install/scripts/agent-install.sh"
  local shared_config
  shared_config="$(bs_docs_core_path "$BS_CLONE_DIR" 2>/dev/null)" || shared_config=""

  if bs_want_docs; then
    [[ -f "$docs_install" ]] || error "仓库中未找到 agent/skills/kb-install/scripts/install.py"
  fi
  if bs_want_agent; then
    [[ -f "$agent_install" ]] || error "仓库中未找到 agent/skills/agent-install/scripts/agent-install.sh"
  fi
  [[ -n "$shared_config" && -f "$shared_config" ]] || error "仓库中未找到 docs-core.sh（foundation 或 scripts）"

  # 克隆后统一加载 SSOT（若预载阶段已 source，此处因 _AGENT_SHARED_DOCS_CONFIG_LOADED 短路）
  # shellcheck disable=SC1090
  source "$shared_config"

  log ''
  info "已加载共享配置（${shared_config#"$BS_CLONE_DIR"/}）"

  # kb-install 依赖 Agent 安装树及其 WORK_SPACE；单选 docs 不补装 Agent。
  if bs_want_agent; then
    bs_run_agent_install "$agent_install"
  fi
  if bs_want_docs; then
    bs_run_docs_install "$docs_install"
  fi

  # 现有装载之后才预览。默认不跑，避免改变原有引导用例。
  if [[ "${BOOTSTRAP_PREVIEW_PROFILES:-}" == 1 ]]; then
    bs_preview_profiles "${BOOTSTRAP_PROFILE_CATALOG:-$BS_CLONE_DIR}"
  fi

  log ''
  info '完成：bootstrap'
}

# 引导只求解清单，不把七种组合复制进预览 HOME。最小组合同样只求解。
bs_distribution_src() {
  local here="${_BOOTSTRAP_SCRIPT_DIR:-}"
  if [[ -z "$here" ]]; then
    here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  fi
  printf '%s\n' "${here}/agent/modules/platform/distribution/src"
}

bs_profile_root() {
  case "$1" in
    minimal) printf '%s\n' core/foundation ;;
    engineering) printf '%s\n' core/engineering ;;
    knowledge) printf '%s\n' knowledge/instance ;;
    ontology) printf '%s\n' knowledge/ontology/engine ;;
    sdx) printf '%s\n' sdx ;;
    development) printf '%s\n' core/development ;;
    full) printf '%s\n' full ;;
    *) error "未知安装组合: $1" ;;
  esac
}

bs_profile_closure() {
  local catalog="${1:?}" root="${2:?}" src
  src="$(bs_distribution_src)"
  PYTHONDONTWRITEBYTECODE=1 "$(bs_python)" - "$src" "$catalog" "$root" <<'PY'
import sys

sys.path.insert(0, sys.argv[1])
from packages import resolve_packages

order = resolve_packages([sys.argv[3]], sys.argv[2])
sys.stdout.write(",".join(order))
PY
}

bs_preview_profiles() {
  local catalog="${1:?}" profile root home closure
  local -a profiles=(minimal engineering knowledge ontology sdx development full)
  for profile in "${profiles[@]}"; do
    root="$(bs_profile_root "$profile")"
    if [[ -n "${BOOTSTRAP_PREVIEW_HOME_ROOT:-}" ]]; then
      home="${BOOTSTRAP_PREVIEW_HOME_ROOT%/}/$profile"
      mkdir -p "$home"
    else
      home="$(mktemp -d "${TMPDIR:-/tmp}/bootstrap-preview.XXXXXX")"
    fi
    # 预览进程的 HOME 是空目录。求解不向该目录或安装目标写包。
    closure="$(HOME="$home" bs_profile_closure "$catalog" "$root")"
    if [[ -n "$(find "$home" -mindepth 1 -print -quit)" ]]; then
      printf '预览写入了安装目标: %s\n' "$profile" >&2
      return 1
    fi
    printf 'profile=%s\nclosure=%s\npreview_home_empty=%s\n' "$profile" "$closure" "$profile"
    if [[ -z "${BOOTSTRAP_PREVIEW_HOME_ROOT:-}" ]]; then
      rm -rf "$home"
    fi
  done
}

bs_sha256_file() {
  "$(bs_python)" -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$1"
}

bs_switch_restore() {
  local target="$1" backup="$2" rel
  if [[ -f "$backup/created.txt" ]]; then
    while IFS= read -r rel; do
      [[ -n "$rel" ]] || continue
      rm -f "$target/$rel"
    done <"$backup/created.txt"
  fi
  if [[ -f "$backup/existed.txt" ]]; then
    while IFS= read -r rel; do
      [[ -n "$rel" ]] || continue
      mkdir -p "$(dirname "$target/$rel")"
      cp "$backup/files/$rel" "$target/$rel"
    done <"$backup/existed.txt"
  fi
  if [[ -f "$backup/lock.bytes" ]]; then
    cp "$backup/lock.bytes" "$target/manifest.lock"
  elif [[ -f "$backup/lock.created" ]]; then
    rm -f "$target/manifest.lock"
  fi
}

# 摘要不一致时不写目标。校验失败时恢复原锁和本次已写的包。
bs_switch_packages() {
  local target="${1:?}" payload="${2:?}"
  local order_file="$payload/order" rel='' expected='' actual='' backup failed=0
  [[ -f "$order_file" ]] || error "缺少安装顺序"
  while IFS=$'\t' read -r rel expected || [[ -n "$rel" ]]; do
    [[ -n "$rel" ]] || continue
    [[ -f "$payload/files/$rel" ]] || error "缺少资源包: $rel"
    actual="$(bs_sha256_file "$payload/files/$rel")"
    if [[ "$actual" != "$expected" ]]; then
      printf '摘要异常: %s\n' "$rel" >&2
      return 1
    fi
  done <"$order_file"

  backup="$(mktemp -d "${TMPDIR:-/tmp}/bootstrap-switch.XXXXXX")"
  : >"$backup/created.txt"
  : >"$backup/existed.txt"
  mkdir -p "$backup/files"
  if [[ -f "$target/manifest.lock" ]]; then
    cp "$target/manifest.lock" "$backup/lock.bytes"
  else
    : >"$backup/lock.created"
  fi
  while IFS=$'\t' read -r rel expected || [[ -n "$rel" ]]; do
    [[ -n "$rel" ]] || continue
    if [[ -f "$target/$rel" ]]; then
      mkdir -p "$backup/files/$(dirname "$rel")"
      cp "$target/$rel" "$backup/files/$rel"
      printf '%s\n' "$rel" >>"$backup/existed.txt"
    else
      printf '%s\n' "$rel" >>"$backup/created.txt"
    fi
    mkdir -p "$(dirname "$target/$rel")"
    cp "$payload/files/$rel" "$target/$rel"
  done <"$order_file"
  if [[ -f "$payload/manifest.lock" ]]; then
    cp "$payload/manifest.lock" "$target/manifest.lock"
  fi

  if [[ "${BOOTSTRAP_INSTALL_INJECT:-}" == verify ]]; then
    bs_switch_restore "$target" "$backup"
    rm -rf "$backup"
    printf '安装校验失败\n' >&2
    return 1
  fi
  while IFS=$'\t' read -r rel expected || [[ -n "$rel" ]]; do
    [[ -n "$rel" ]] || continue
    actual="$(bs_sha256_file "$target/$rel")"
    if [[ "$actual" != "$expected" ]]; then
      failed=1
      break
    fi
  done <"$order_file"
  if ((failed != 0)); then
    bs_switch_restore "$target" "$backup"
    rm -rf "$backup"
    printf '安装校验失败\n' >&2
    return 1
  fi
  rm -rf "$backup"
}

# 发布计划失败时不切换安装目标。成功时只打印计划，不在这里写目标。
bs_apply_release_plan() {
  local previous="${1:?}" packages="${2:?}" target="${3:?}" src status
  src="$(bs_distribution_src)"
  set +e
  PYTHONDONTWRITEBYTECODE=1 "$(bs_python)" - "$src" "$previous" "$packages" <<'PY' >&2
import json
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from release import release_plan

previous = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
packages = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
given = packages.get("bytes") or {}
if isinstance(given, dict):
    packages["bytes"] = {
        name: value.encode("utf-8") if isinstance(value, str) else value
        for name, value in given.items()
    }
try:
    plan = release_plan(previous, packages)
except ValueError as exc:
    print(str(exc), file=sys.stderr)
    raise SystemExit(1)
sys.stderr.write(json.dumps(plan, ensure_ascii=False) + "\n")
PY
  status=$?
  set -e
  if ((status != 0)); then
    return "$status"
  fi
  # target 保留给调用方；摘要错误已经在上面返回，这里不写安装目标。
  [[ -d "$target" ]] || return 1
  return 0
}

[[ "${BOOTSTRAP_SOURCE_ONLY:-}" == 1 ]] || bs_main "$@"
