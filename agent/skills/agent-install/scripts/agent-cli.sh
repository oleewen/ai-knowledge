#!/usr/bin/env bash
# agent-cli.sh — 参数解析与只读准备；由 agent-install.sh source。

agent_install_usage() {
  cat >&2 <<'EOF'
用法: agent-install.sh [选项]（Bash 5+）

将元库 agent/ 中选定资源写入 $HOME/.agents，并在 target 下链接所选 IDE。
不写工程 .docsconfig；configs/WORK_SPACE 始终写入 $HOME/.agents，且不链接到 IDE。
默认会实跑；预览须显式传 --dry-run。各层 README 不安装，references/README.md 例外。
研发测试/评测、缓存及 .DS_Store 仍不安装，README 例外不穿透这些目录的排除规则。
同步范围内旧研发资源会清理；保留技能执行所需的产物校验脚本。
所选分类也会为共享树中已有的第三方资源建立 IDE 链接，不覆盖其内容。
同一安装源上次管理、本次源端已删除的类别根项会清理；无清单记录的本地/第三方项保留。

选项（同时支持 --key=value）
  --meta PATH       元库根目录；仓库内默认本仓。已安装副本在无 --from
                    且需装元库分类时必须显式传入
  --scope SCOPE     a=全部 | r=rules | s=skills | m=modules（按包选择） | sh=scripts
                    c|cli=IDE 固定 venv CLI | k|knowledge=knowledge+references
                    默认 a
  --from PATH       追加/外部安装源（可重复，只接受路径）。可为：元库根（含 agent/）、
                    agent/ 树、单分类目录、cli/ 或单 CLI 包（含 install.yaml）、
                    单技能根（含 SKILL.md）或多技能父目录。按 --scope 安装；
                    无 --meta 时可独立使用。装 skill 时若 SKILL.md 声明 cli:
                    会同时安装依赖 CLI。包名请改用 --packages
  --target PATH     IDE 软链父目录；默认 $HOME
  --agents LIST     cursor、codex、claude、trae、kiro、workbuddy；逗号或空格分隔
                    a|all 表示全部，须单独使用；默认 cursor,codex,claude
  --workspace PATH  工作区目录，写入 configs/WORK_SPACE
                    省略时从 cwd 上溯 .docsconfig 的 AGENT_ROOT/AGENT_DIR
                    读取对应 configs/WORK_SPACE；无法推断则必须显式传入
                    推断值与既有全局值冲突时，仅预览；确认后显式传入所选值
  --packages LIST   选择源（逗号分隔，可同时是路径或包名）：能解析为已有目录的
                    token 按路径处理，否则按包名处理；不能混用路径与包名，
                    一次调用只能给一个 --packages。启用清单预检、精确版本与锁
  --packages-file P 固定预览计划 JSON（只收包名）；执行时直接消费该计划并核对
                    来源、版本和摘要。计划里显式列出的发布技能照常执行
  --lock PATH       期望的 manifest.lock（只收包名）；失配时零目标写入
  --dry-run         只读预览（输出精确版本、来源、目标路径和制品摘要）
  -h, --help        显示帮助

默认不安装 agent-publish 与 kb-publish（含 --scope=a/s、整树与技能父目录来源）；
只有 --packages 点名这两个包名，或直接指向单个发布技能目录的路径才显式安装，
并解析其完整依赖闭包。旧环境已装的发布技能、IDE 链接与归属记录保持不变。
AGENT_INSTALL_PACKAGES 与 --packages-file/--lock 只接受包名，不接受路径。

AGENTS_OPT 是省略 --agents 时的默认值。target 与 workspace 用途不同。
工程 target 在显式提供 workspace 时不要求 .docsconfig。
仅装外部技能（含其 cli: 依赖）：--scope=s --from /path/to/ops-diagnose --agents=cursor,codex
仅装 CLI：--scope=c --from /path/to/agent/cli/ops-diagnose --agents=cursor,codex
外部整树：--scope=a --from /path/to/enterprise-or-meta --agents=cursor,codex
元库 + 外部：--meta /path/to/ai-knowledge --scope=s --from /path/to/enterprise/skills

示例（仓库根执行）
  bash agent/skills/agent-install/scripts/agent-install.sh --scope=a --target "$HOME" --agents=codex --workspace ~/workspaces --dry-run
EOF
}

agent_install_require_value() {
  [[ -n "${2:-}" && "$2" != -* ]] || error "缺少 $1 值（不能用下一项选项代替）"
}

agent_install_parse_args() {
  local option key value packages_seen=0
  FROM_PATHS=()
  while (( $# > 0 )); do
    option="${1%%=*}"
    case "$option" in
      --meta) key=repo_root ;;
      --scope) key=scope ;;
      --from) key=from ;;
      --target) key=target_abs ;;
      --agents) key=agents_opt ;;
      --workspace) key=workspace ;;
      --packages)
        if (( packages_seen == 1 )); then
          error "重复的 --packages 选项"
        fi
        packages_seen=1
        key=packages
        ;;
      --packages-file) key=packages_file ;;
      --lock) key=lock ;;
      --dry-run) [[ "$1" == --dry-run ]] || cli_unknown_arg "$1"; CFG[dry_run]=1; shift; continue ;;
      -h|--help) [[ "$1" == "$option" ]] || cli_unknown_arg "$1"; agent_install_usage; exit 0 ;;
      *) cli_unknown_arg "$1" ;;
    esac
    if [[ "$1" == *=* ]]; then
      value="${1#*=}"
      shift
    else
      shift
      agent_install_require_value "$option" "${1:-}"
      value="$1"
      shift
      if [[ "$option" == --agents ]]; then
        while (( $# > 0 )) && [[ "$1" != -* ]]; do
          value+=",$1"
          shift
        done
      fi
    fi
    agent_install_require_value "$option" "$value"
    [[ "$value" != *$'\n'* && "$value" != *$'\r'* ]] || error "$option 不支持换行"
    if [[ "$option" == --from ]]; then
      FROM_PATHS+=("$value")
    else
      CFG[$key]="$value"
    fi
  done
  if [[ -n "${CFG[packages_file]:-}" && -n "${CFG[packages]:-}" ]]; then
    error "--packages-file 是固定计划，不能与 --packages 同时使用"
  fi
  if [[ -n "${CFG[packages_file]:-}" && -n "${CFG[lock]:-}" ]]; then
    error "--packages-file 是固定计划，不能与 --lock 同时使用"
  fi
  if [[ -n "${CFG[packages_file]:-}" && ${#FROM_PATHS[@]} -gt 0 ]]; then
    error "--packages-file 是固定计划，不能与 --from 同时使用"
  fi
  agent_install_classify_package_tokens
  if [[ "${CFG[scope]}" == [sSm] && -n "${AGENT_INSTALL_PACKAGES:-}" ]]; then
    (( ${#FROM_PATHS[@]} == 0 )) || error "AGENT_INSTALL_PACKAGES 不能混用路径和包名"
    if [[ -z "${CFG[packages]}" && -z "${CFG[packages_file]}" ]]; then
      CFG[packages]="$AGENT_INSTALL_PACKAGES"
    fi
  fi
  agent_install_collect_explicit_publish_paths
  agent_install_select_manifest_paths
}

# 单包目录在清单所属目录树内求解。无清单的外部技能和分类仍走目录安装。
agent_install_select_manifest_paths() {
  [[ "${CFG[scope]}" == [sSm] && ${#FROM_PATHS[@]} -gt 0 ]] || return 0
  [[ -z "${CFG[lock]}" ]] || error "--lock 只接受包名，不能与 --from 同时使用"
  local raw path catalog="" root
  local -a paths=()
  for raw in "${FROM_PATHS[@]}"; do
    path="$(strip_trailing_slash "$(abs_path "$raw")")"
    [[ -f "$path/manifest.yaml" ]] || continue
    case "$path" in
      */skills/*) root="${path%/skills/*}" ;;
      */modules/*) root="${path%/modules/*}" ;;
      *) continue ;;
    esac
    [[ -z "$catalog" || "$root" -ef "$catalog" ]] || error "包路径来自不同元库: $path"
    catalog="$root"
    paths+=("$path")
  done
  (( ${#paths[@]} > 0 )) || return 0
  # 发布技能保留专用的元库消歧和显式 --meta 优先规则。
  (( ${#EXPLICIT_PUBLISH_SKILL_PATHS[@]} < ${#paths[@]} )) || return 0
  (( ${#paths[@]} == ${#FROM_PATHS[@]} )) || error "单包路径不能与分类目录混用"
  root="${CFG[repo_root]:-$catalog}"
  [[ -d "$root/agent" ]] && root="$root/agent"
  [[ "$root" -ef "$catalog" ]] || error "--meta 与包来源不一致: $catalog"
  CFG[repo_root]="$catalog"
  CFG[packages]="$("$(agent_install_venv_python)" -B - "${paths[@]}" <<'PY'
import sys
from pathlib import Path
import yaml

names = []
for raw in sys.argv[1:]:
    path = Path(raw)
    data = yaml.safe_load((path / "manifest.yaml").read_bytes())
    name = data["name"]
    if not name or "," in name or not path.as_posix().endswith(f"/{data['kind']}s/{name}"):
        sys.exit(f"清单与包路径不匹配: {path}")
    names.append(name)
print(",".join(names))
PY
)" || error "包路径清单无效"
  FROM_PATHS=()
}

# 非 CLI 入口（--packages-file / --lock）冻结为包名语义：收到路径 token 时零写入失败。
agent_install_frozen_packages_mode() {
  [[ -n "${CFG[packages_file]:-}" || -n "${CFG[lock]:-}" ]]
}

# 包名语法（与 manifest identity 一致）：小写字母/数字/短横线分段，允许命名空间斜杠。
# 路径 token 的判定只基于字面形式，绝不依赖当前工作目录或同名的既有目录。
agent_install_is_package_name() {
  local token="$1"
  [[ "$token" =~ ^[a-z0-9]+(-[a-z0-9]+)*(/[a-z0-9]+(-[a-z0-9]+)*)*$ ]]
}

agent_install_is_path_token() {
  local token="$1"
  [[ "$token" == /* || "$token" == "~"* || "$token" == ./* || "$token" == ../* || "$token" == *\\* ]] && return 0
  return 1
}

agent_install_classify_package_tokens() {
  local raw="${CFG[packages]:-}" rest token resolved
  local path_seen=0 package_seen=0
  local -a path_tokens=() package_tokens=()
  [[ -n "$raw" ]] || return 0
  [[ "$raw" != *',' ]] || error "--packages 不能包含空值"

  # 逗号是同一 --packages 选项内的分隔符；逐项判型，空项不做静默跳过。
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
    [[ -n "$token" ]] || error "--packages 不能包含空值"

    # 冻结入口只接受字面包名；路径语法始终按路径处理，同名目录不能改变冻结语义。
    if agent_install_frozen_packages_mode; then
      if agent_install_is_path_token "$token"; then
        error "--packages 在 --packages-file/--lock 模式只接受包名，不接受路径: $raw"
      fi
      agent_install_is_package_name "$token" \
        || error "--packages 在 --packages-file/--lock 模式只接受包名，不接受路径: $raw"
      package_seen=1
      package_tokens+=("$token")
      continue
    fi
    resolved="$(strip_trailing_slash "$(abs_path "$token")")"
    if [[ -d "$resolved" ]]; then
      path_seen=1
      path_tokens+=("$token")
    else
      package_seen=1
      package_tokens+=("$token")
    fi
  done

  if (( path_seen == 1 && package_seen == 1 )); then
    error "--packages 不能混用路径和包名: $raw"
  fi
  if (( package_seen == 1 && ${#FROM_PATHS[@]} > 0 )); then
    error "--packages 不能混用路径和包名: $raw"
  fi
  if (( path_seen == 1 )); then
    FROM_PATHS+=("${path_tokens[@]}")
    CFG[packages]=""
  else
    local IFS=','
    CFG[packages]="${package_tokens[*]}"
  fi
}

# 仅按 scope 展开开关与分类列表；目录存在性在 init / validate 阶段检查。
agent_install_select_resources() {
  validate_agent_scope_token "${CFG[scope]}" \
    || error "无效 --scope: ${CFG[scope]}（支持 a|r|s|m|sh|c|cli|k|knowledge）"
  agent_scope_apply "${CFG[scope]}" INSTALL_RULES INSTALL_SKILLS INSTALL_SCRIPTS INSTALL_KNOWLEDGE INSTALL_CLI
  INSTALL_CATEGORIES=()
  if [[ "${CFG[scope]}" == m ]]; then
    [[ -n "${CFG[packages]}" || -n "${CFG[packages_file]}" ]] || error "scope=m 需要选择模块包"
    INSTALL_CATEGORIES+=(modules)
  fi
  (( INSTALL_SCRIPTS == 1 )) && INSTALL_CATEGORIES+=(scripts)
  (( INSTALL_RULES == 1 )) && INSTALL_CATEGORIES+=(rules)
  (( INSTALL_SKILLS == 1 )) && INSTALL_CATEGORIES+=(skills)
  # 知识契约真源在 modules/；旁路安装（不进 INSTALL_CATEGORIES，避免 --from 强制）
  # skills/routing.md 随 skills 安装
  # 避免末句 ((0)) && … 在 set -e 下把函数返回值变成非 0。
  return 0
}

agent_install_is_cli_package_dir() {
  local path="$1"
  [[ -d "$path" && -f "$path/install.yaml" && -f "$path/pyproject.toml" ]]
}

# 判断 --from 路径是否提供某分类（只读探测，安装阶段再报详细错误）。
agent_install_from_provides_category() {
  local path="$1" category="$2" base child
  path="$(strip_trailing_slash "$(abs_path "$path")")"
  [[ -d "$path" ]] || return 1
  if [[ "$category" == scripts ]] && [[ -f "$path/agent/modules/core/foundation/scripts/docs-core.sh" ||
      -f "$path/modules/core/foundation/scripts/docs-core.sh" ]]; then
    return 0
  fi
  if [[ -d "$path/agent" ]]; then
    if [[ "$category" == cli ]]; then
      [[ -d "$path/agent/cli" ]] && return 0
      return 1
    fi
    [[ -d "$path/agent/$category" ]] && return 0
    return 1
  fi
  base="${path##*/}"
  if [[ "$base" == "$category" ]]; then
    return 0
  fi
  if [[ "$category" == cli ]]; then
    agent_install_is_cli_package_dir "$path" && return 0
    local _nullglob_was_set=1
    nullglob_enable _nullglob_was_set
    for child in "$path"/*; do
      if agent_install_is_cli_package_dir "$child"; then
        nullglob_restore _nullglob_was_set
        return 0
      fi
    done
    nullglob_restore _nullglob_was_set
    [[ -d "$path/cli" ]] && return 0
    return 1
  fi
  # agent/ 树：直接含分类子目录
  if [[ -d "$path/$category" ]]; then
    case "$base" in
      agent) return 0 ;;
    esac
    # 未以 agent 命名时：若含多个标准分类，仍视为 agent 树
    local hits=0
    for child in rules skills scripts knowledge references cli; do
      [[ -d "$path/$child" ]] && hits=$((hits + 1))
    done
    (( hits >= 2 )) && return 0
  fi
  if [[ "$category" == skills ]]; then
    [[ -f "$path/SKILL.md" ]] && return 0
    local _nullglob_was_set=1
    nullglob_enable _nullglob_was_set
    for child in "$path"/*; do
      if [[ -d "$child" && -f "$child/SKILL.md" ]]; then
        nullglob_restore _nullglob_was_set
        return 0
      fi
    done
    nullglob_restore _nullglob_was_set
  fi
  return 1
}

agent_install_from_requires_docs_core() {
  local path="$1" candidate
  path="$(strip_trailing_slash "$(abs_path "$path")")"
  if [[ -d "$path/agent" ]]; then
    candidate="$path/agent/modules/core/foundation/scripts/docs-core.sh"
    [[ -f "$candidate" ]] || candidate="$path/agent/scripts/docs-core.sh"
  elif [[ -f "$path/modules/core/foundation/scripts/docs-core.sh" ]]; then
    return 0
  elif [[ -d "$path/scripts" ]]; then
    candidate="$path/scripts/docs-core.sh"
  elif [[ "${path##*/}" == scripts ]]; then
    candidate="$path/docs-core.sh"
  else
    return 1
  fi
  [[ -f "$candidate" ]]
}

agent_install_init_repo_root() {
  local has_from=0
  (( ${#FROM_PATHS[@]} > 0 )) && has_from=1

  if [[ -z "${CFG[repo_root]}" ]]; then
    local candidate
    candidate="$(abs_path "$SCRIPT_DIR/../../../..")"
    if [[ "$SCRIPT_DIR" -ef "$candidate/agent/skills/agent-install/scripts" ]]; then
      # 源码入口：仅在未给 --from 时默认本仓；有 --from 则只装外部源。
      if (( has_from == 0 )); then
        CFG[repo_root]="$candidate"
      else
        CFG[repo_root]=""
      fi
    elif (( has_from == 1 )); then
      CFG[repo_root]=""
    else
      error "已安装副本须传 --meta <元库根目录>，或使用 --from <安装源路径>"
    fi
  fi

  if [[ -n "${CFG[repo_root]}" ]]; then
    CFG[repo_root]="$(strip_trailing_slash "$(abs_path "${CFG[repo_root]}")")"
  fi

  if [[ -z "${CFG[repo_root]}" ]]; then
    (( has_from == 1 )) || error "缺少 --meta <元库根目录> 或 --from <安装源路径>"
    local category covered raw path base need_core=0
    if (( ${#INSTALL_CATEGORIES[@]} == 0 )) && (( INSTALL_CLI != 1 )); then
      error "当前 scope 未选择可安装资源"
    fi
    for category in "${INSTALL_CATEGORIES[@]}"; do
      covered=0
      for raw in "${FROM_PATHS[@]}"; do
        if agent_install_from_provides_category "$raw" "$category"; then
          covered=1
          break
        fi
      done
      (( covered == 1 )) || error "当前 scope 需要 ${category}，但 --from 未提供该分类"
    done
    if (( INSTALL_CLI == 1 )); then
      covered=0
      for raw in "${FROM_PATHS[@]}"; do
        if agent_install_from_provides_category "$raw" cli; then
          covered=1
          break
        fi
      done
      # 仅 scope=c 强制 CLI 源；scope=a 无 cli/ 时跳过。skill 的 cli: 依赖在安装阶段解析。
      case "${CFG[scope]}" in
        c|C|cli)
          (( covered == 1 )) || error "当前 scope 需要 cli，但 --from 未提供 CLI 源（含 install.yaml）"
          ;;
      esac
    fi
    # 单分类/技能/CLI 路径不强制 docs-core；元库根或 agent 树才要求。
    for raw in "${FROM_PATHS[@]}"; do
      path="$(strip_trailing_slash "$(abs_path "$raw")")"
      [[ -d "$path" ]] || continue
      if [[ -d "$path/agent" ]]; then
        need_core=1
        break
      fi
      base="${path##*/}"
      if [[ "$base" == agent ]]; then
        need_core=1
        break
      fi
      local hits=0 child
      for child in rules skills scripts semantics layouts protocols cli; do
        [[ -d "$path/$child" ]] && hits=$((hits + 1))
      done
      if (( hits >= 2 )); then
        need_core=1
        break
      fi
      if [[ "$base" == scripts ]]; then
        need_core=1
        break
      fi
    done
    if (( need_core == 1 )) && (( INSTALL_SCRIPTS == 1 || INSTALL_RULES == 1 || INSTALL_KNOWLEDGE == 1 )); then
      covered=0
      for raw in "${FROM_PATHS[@]}"; do
        if agent_install_from_requires_docs_core "$raw"; then
          covered=1
          break
        fi
      done
      (( covered == 1 )) || error "当前 scope 需要 docs-core.sh，但 --from 源中未找到"
    fi
    return 0
  fi

  # 显式包选择走清单解析；不要求旧分类目录齐全。
  if [[ -n "${CFG[packages]:-}" || -n "${CFG[packages_file]:-}" || -n "${CFG[lock]:-}" ]]; then
    return 0
  fi

  local rr="${CFG[repo_root]}" category
  for category in "${INSTALL_CATEGORIES[@]}"; do
    if [[ -d "$rr/agent/$category" ]]; then
      continue
    fi
    # rules 已迁入 modules 后允许缺省 rules/；契约由 modules 安装路径覆盖。
    if [[ "$category" == rules && -d "$rr/agent/modules" ]]; then
      continue
    fi
    # scripts 已迁出顶层：foundation 物化到安装树，允许缺省 agent/scripts/。
    if [[ "$category" == scripts ]] && \
       [[ -f "$rr/agent/modules/core/foundation/scripts/docs-core.sh" ]]; then
      continue
    fi
    error "未找到 agent/${category}: $rr/agent/$category"
  done
  if (( INSTALL_CLI == 1 )) && [[ ! -d "$rr/agent/cli" ]]; then
    # 元库无 cli/ 时允许：可能仅靠 --from 或 skill 无 cli 依赖。
    :
  fi
  # 完整元库布局才强制 docs-core；仅 skills/cli 时可装公司仓等精简树。
  if (( INSTALL_SCRIPTS == 1 || INSTALL_RULES == 1 || INSTALL_KNOWLEDGE == 1 )); then
    [[ -f "$rr/agent/modules/core/foundation/scripts/docs-core.sh" || -f "$rr/agent/scripts/docs-core.sh" ]] || error "未找到 docs-core.sh（foundation 或 scripts）: $rr"
  fi
}

agent_install_apply_agents() {
  local ao="${CFG[agents_opt]:-${AGENTS_OPT:-$DEFAULT_AGENTS_OPT}}"
  validate_agents "$ao" \
    || error "无效 --agents: ${ao}（支持 cursor、codex、claude、trae、kiro、workbuddy；a|all 须单独使用）"
  read -ra ENABLED_AGENTS <<< "$(normalize_agents "$ao")"
}

# 未传 --workspace 时：.docsconfig 的 AGENT_ROOT/AGENT_DIR → configs → WORK_SPACE
agent_install_resolve_workspace() {
  if [[ -n "${CFG[workspace]:-}" ]]; then
    CFG[workspace]="$(strip_trailing_slash "$(abs_path "${CFG[workspace]}")")"
    return 0
  fi

  local cfg_path rd dd ar kt ad configs_path raw
  cfg_path="$(docsconfig_find_path 2>/dev/null || true)"
  if [[ -z "${cfg_path}" || ! -f "${cfg_path}" ]]; then
    error "缺少 --workspace <工作区目录>（未找到 .docsconfig，无法推断 WORK_SPACE）"
  fi

  rd='' dd='' ar='' kt='' ad=''
  docsconfig_read_into "${cfg_path}" rd dd ar kt ad || error "解析 .docsconfig 失败: ${cfg_path}"
  if [[ -z "${ar}" || -z "${ad}" ]]; then
    error "缺少 --workspace <工作区目录>（.docsconfig 无 AGENT_ROOT/AGENT_DIR: ${cfg_path}）"
  fi

  configs_path="$(docsconfig_configs_file "${ar}" "${ad}")"
  raw="$(docsconfig_read_workspace_raw "${configs_path}" 2>/dev/null || true)"
  if [[ -z "${raw}" ]]; then
    error "缺少 --workspace <工作区目录>（${configs_path} 无 WORK_SPACE）"
  fi

  CFG[workspace]="$(strip_trailing_slash "$(docsconfig_normalize_root_value "${raw}")")"
  info "未传 --workspace，沿用 ${configs_path} 的 WORK_SPACE=${CFG[workspace]}"

  # 推断只提供候选值，不能代替对既有全局工作区变更的确认。
  local global_configs existing_raw existing
  global_configs="${CFG[store_abs]}/configs"
  existing_raw="$(docsconfig_read_workspace_raw "$global_configs" 2>/dev/null || true)"
  if [[ -n "$existing_raw" ]]; then
    existing="$(strip_trailing_slash "$(docsconfig_normalize_root_value "$existing_raw")")"
    if [[ "$existing" != "${CFG[workspace]}" ]]; then
      warn "WORK_SPACE 冲突：${global_configs} 当前为 ${existing}；${configs_path} 推断为 ${CFG[workspace]}"
      if [[ "${CFG[dry_run]}" != 1 ]]; then
        error '未写入：请确认工作区后用 --workspace 显式传入所选值'
      fi
      warn '本次仅预览；实跑前须确认并用 --workspace 显式传入所选值'
    fi
  fi
}

# 允许新目录；逐段解析才能检查 missing/../file，并保留已有软链后的 .. 语义。
agent_install_normalize_target() {
  local resolved=/ part candidate
  local -a parts=()
  IFS=/ read -ra parts <<< "$1"
  for part in "${parts[@]}"; do
    case "$part" in
      ''|.) continue ;;
      ..) resolved="$(dirname "$resolved")"; continue ;;
    esac
    candidate="${resolved%/}/$part"
    if [[ -d "$candidate" ]]; then
      resolved="$(cd -P "$candidate" && pwd)" || error "无法访问 --target 目录: $candidate"
    elif [[ -e "$candidate" || -L "$candidate" ]]; then
      error "--target 路径不能作为目录使用: $candidate"
    else
      resolved="$candidate"
    fi
  done
  printf '%s\n' "$resolved"
}

agent_install_prepare() {
  # 来源路径在 prepare 阶段一次校验；任何无效来源都必须早于目标目录创建失败。
  local _from_path
  for _from_path in "${FROM_PATHS[@]+"${FROM_PATHS[@]}"}"; do
    agent_install_classify_from "$_from_path" >/dev/null
  done
  # scope 先展开，再按所选分类校验 meta / --from。
  agent_install_select_resources
  agent_install_init_repo_root
  agent_install_apply_agents
  [[ -n "${HOME:-}" ]] || error "需要 HOME 环境变量"
  CFG[home_abs]="$(abs_path "$HOME")"
  CFG[store_abs]="$(strip_trailing_slash "$(abs_path "${CFG[home_abs]}/.agents")")"
  CFG[target_abs]="$(strip_trailing_slash "$(abs_path "${CFG[target_abs]:-${CFG[home_abs]}}")")"
  CFG[target_abs]="$(agent_install_normalize_target "${CFG[target_abs]}")"
  agent_install_resolve_workspace
  CFG[stamp]="$(date +%Y-%m-%d_%H-%M-%S)"
}
