#!/usr/bin/env bash
# docs-install 私有写入阶段：预检通过后才调用。

# 备份采用共享 helper；失败时主入口报告同一目录。
backup_path() {
  docs_backup_path_to_init "${CFG[target_dir]}" "$1" "$DOC_INIT_STAMP" "${CFG[dry_run]}"
}

get_backup_root() { printf '%s/.docs-init/%s' "${CFG[target_dir]}" "$DOC_INIT_STAMP"; }

# 备份并清空 DOC_DIR（保留目录本身）
reset_docs_dir_with_backup() {
  local docs_dir="${CFG[docs_abs]}"
  [[ -n "$docs_dir" && "$docs_dir" != '/' ]] || error "拒绝清空非法 DOC_DIR: ${docs_dir:-<empty>}"

  if [[ ! -d "$docs_dir" ]]; then
    info "DOC_DIR 不存在，创建空目录后继续: $docs_dir"
    ensure_dir "$docs_dir"
    return 0
  fi

  local -a entries=()
  local p
  while IFS= read -r -d '' p; do
    # 仅原位保留 knowledge-links（含 dependency）；不保留 DOC_DIR 内操作历史。
    local base
    base="$(basename "$p")"
    [[ "$base" != knowledge-links.yaml && "$base" != ontology ]] || continue
    entries+=("$p")
  done < <(find "$docs_dir" -mindepth 1 -maxdepth 1 -print0 2>/dev/null || true)

  if (( ${#entries[@]} == 0 )); then
    info "DOC_DIR 已为空，无需清理: $docs_dir"
    return 0
  fi

  info ">>> 知识库同步前备份并清空 DOC_DIR: $docs_dir"

  if [[ "${CFG[dry_run]}" == '1' ]]; then
    local e
    for e in "${entries[@]}"; do
      log "[dry-run] 备份并移出: $e → $(get_backup_root)/..."
    done
    return 0
  fi

  local e
  for e in "${entries[@]}"; do
    backup_path "$e"
  done
  ensure_dir "$docs_dir"
  info "DOC_DIR 模板内容已清空（保留目录与 knowledge-links）: $docs_dir"
}

# 知识库安装并写入 .docsconfig 后：建 .agents 软链（非 meta）并按模式重写路径
# 实现见 lib/rewrite.sh、lib/agent-layout.sh
docs_install_rewrite_agent_paths() {
  [[ "${CFG[dry_run]}" == 0 ]] || return 0
  local rd='' dd='' agent_root='' knowledge_type='' agent_dir='' mode=consumer
  docsconfig_read_into "${CFG[config_file]}" rd dd agent_root knowledge_type agent_dir
  [[ "$knowledge_type" != meta ]] || mode=meta
  if [[ "$mode" == consumer ]]; then
    ensure_docs_agents_symlink "${CFG[docs_abs]}" "$agent_root" "$agent_dir" 0
  fi
  rewrite_docs_agent_paths "${CFG[docs_abs]}" "$mode"
}

# 步骤 1a：application/ 全量 → 目标（standalone 或默认）
install_application_full_to_docs() {
  local src_root="${CFG[source_dir]}"
  local dst_root="${CFG[docs_abs]}"

  [[ -d "$src_root" ]] || error "未找到 application 目录: $src_root"
  info ">>> 初始化 application/（全量）→ 目标文档目录"
  info "    源:   $src_root"
  info "    目标: $dst_root"

  local rel src_f dst_f
  while IFS= read -r -d '' rel; do
    rel="${rel#./}"
    [[ -z "$rel" ]] && continue
    [[ "$rel" != knowledge-links.yaml ]] || continue
    case "$rel" in .agents|.codex|.cursor|.claude|.trae|.kiro|.workbuddy) continue ;; esac
    # 仅排除 application/ 根部多版本 README（子目录 README.md 须照常同步）
    # 根级 DESIGN.md 随源树整文件覆盖同步（DESIGN = 层设计入口模板）
    [[ "$rel" == 'README.md' || "$rel" == 'README-s.md' || "$rel" == 'README-c.md' ]] && continue

    src_f="$src_root/$rel"
    dst_f="$dst_root/$rel"
    io_copy_file "$src_f" "$dst_f"
  done < <(cd "$src_root" && find . -type f -print0)

  # standalone 使用 README-s.md 作为目标 README.md；缺失则回退 README.md
  local readme_src="$src_root/README-s.md"
  [[ -f "$readme_src" ]] || readme_src="$src_root/README.md"
  if [[ -f "$readme_src" ]]; then
    io_copy_file "$readme_src" "$dst_root/README.md"
  fi

  info "    application/ 全量同步完成"
}

# 步骤 1b：application/ §2.1 核心子集（central + type=application）
install_application_subset_to_docs() {
  local src_root="${CFG[source_dir]}"
  local dst_root="${CFG[docs_abs]}"

  [[ -d "$src_root" ]] || error "未找到 application 目录: $src_root"
  info ">>> 初始化 application/（§2.1 核心子集，central + type=application）→ 目标"
  info "    源:   $src_root"
  info "    目标: $dst_root"

  local d rel src_f dst_f
  for d in knowledge; do
    [[ -d "$src_root/$d" ]] || { warn "§2.1 子集：跳过缺失目录 application/$d"; continue; }
    while IFS= read -r -d '' rel; do
      rel="${rel#./}"
      [[ -z "$rel" ]] && continue
      src_f="$src_root/$d/$rel"
      dst_f="$dst_root/$d/$rel"
      io_copy_file "$src_f" "$dst_f"
    done < <(cd "$src_root/$d" && find . -type f -print0)
  done

  local base
  for base in DESIGN.md; do
    [[ -f "$src_root/$base" ]] || continue
    io_copy_file "$src_root/$base" "$dst_root/$base"
  done

  # central 使用 README-c.md 作为目标 README.md；缺失则回退 README.md
  local readme_src="$src_root/README-c.md"
  [[ -f "$readme_src" ]] || readme_src="$src_root/README.md"
  if [[ -f "$readme_src" ]]; then
    io_copy_file "$readme_src" "$dst_root/README.md"
  fi

  info "    application/ §2.1 子集同步完成"
}

# 步骤 1c：仓库顶层 system/、solution/ 或 company/ → 目标
# 用法：install_org_template_to_docs <label> <src_root>
install_org_template_to_docs() {
  local label="$1" src_root="$2"
  local dst_root="${CFG[docs_abs]}"

  [[ -d "$src_root" ]] || error "未找到 ${label}/ 目录: $src_root"
  info ">>> 初始化 ${label}/ → 目标文档目录（${label} 知识库根）"
  info "    源:   $src_root"
  info "    目标: $dst_root"

  local rel src_f dst_f
  while IFS= read -r -d '' rel; do
    rel="${rel#./}"
    [[ -z "$rel" ]] && continue
    [[ "$rel" != knowledge-links.yaml ]] || continue
    case "$rel" in .agents|.codex|.cursor|.claude|.trae|.kiro|.workbuddy) continue ;; esac
    src_f="$src_root/$rel"
    dst_f="$dst_root/$rel"
    io_copy_file "$src_f" "$dst_f"
  done < <(cd "$src_root" && find . -type f -print0)

  info "    ${label}/ 同步完成"
}

# 建联改由 /docs-link 技能（agent-install 已装技能树）；不再向目标仓拷贝 docs-link 脚本。

# 清单原位保留，模板复制不触碰；预读指纹贯穿安装阶段直至 meta 写入。
_DOCS_INSTALL_LINKS_BASELINE=""

_docs_install_federation_write() {
  local ah
  ah="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
  if [[ -f "$ah/dev/tooling/tools/federation-write.py" ]]; then
    printf '%s\n' "$ah/dev/tooling/tools/federation-write.py"
  else
    printf '%s\n' "$ah/scripts/tools/federation-write.py"
  fi
}

docs_install_stash_knowledge_links() {
  local src="${CFG[docs_abs]}/knowledge-links.yaml" write_tool
  knowledge_links_validate_file_target "$src" || return 1
  [[ "${CFG[dry_run]}" == 0 ]] || return 0
  write_tool="$(_docs_install_federation_write)"
  _DOCS_INSTALL_LINKS_BASELINE="$(run_python -B "$write_tool" fingerprint "$src")" || return 1
}

docs_install_restore_knowledge_links() {
  [[ "${CFG[dry_run]}" == 0 ]] || return 0
  local write_tool current
  write_tool="$(_docs_install_federation_write)"
  current="$(run_python -B "$write_tool" fingerprint "${CFG[docs_abs]}/knowledge-links.yaml")" || return 1
  [[ "$current" == "$_DOCS_INSTALL_LINKS_BASELINE" ]] || { warn '安装期间清单指纹变化，保留外部编辑并停止'; return 1; }
}

# 在文档目录/knowledge-links.yaml upsert 恰好一条 type:meta（指向装机源仓）
# doc_dir = 目标 KNOWLEDGE_TYPE（= CFG[type]）；多条时保留第一条并覆盖，丢弃其余 meta
docs_install_upsert_knowledge_meta() {
  local links_file meta_repo meta_path child_kind parent_kind

  [[ -n "${CFG[docs_abs]:-}" ]] || return 0
  links_file="${CFG[docs_abs]}/knowledge-links.yaml"
  knowledge_links_validate_file_target "$links_file" || return 1

  meta_repo="${CFG[meta_repo]}"
  meta_path="${CFG[meta_path_stored]}"

  case "${CFG[type]}" in
    application) child_kind='app'; parent_kind='sys' ;;
    system)      child_kind='app'; parent_kind='solution' ;;
    solution)    child_kind='sys'; parent_kind='company' ;;
    company)     child_kind='solution'; parent_kind='none' ;;
    *) error "内部错误：未知 type=${CFG[type]}" ;;
  esac

  if [[ "${CFG[dry_run]}" == '1' ]]; then
    log "[dry-run] upsert type:meta → ${links_file}"
    log "[dry-run]   repository=${meta_repo}"
    log "[dry-run]   path=${meta_path}"
    log "[dry-run]   doc_dir=${CFG[type]}"
    return 0
  fi

  local write_tool
  write_tool="$(_docs_install_federation_write)"
  local -a baseline=()
  [[ -z "${_DOCS_INSTALL_LINKS_BASELINE:-}" ]] || baseline=(--baseline "$_DOCS_INSTALL_LINKS_BASELINE")
  run_python -B "$write_tool" meta-upsert \
    "${CFG[docs_abs]}" "$meta_repo" "$meta_path" "${CFG[type]}" "${baseline[@]}" || return 1
  info "已登记 type:meta → ${links_file}（doc_dir=${CFG[type]}）"
}

docs_install_copy_templates() {
  case "${CFG[type]}" in
    application)
      if [[ "${CFG[mode]}" == 'central' ]]; then
        install_application_subset_to_docs
      else
        install_application_full_to_docs
      fi
      ;;
    system|solution|company) install_org_template_to_docs "${CFG[type]}" "${CFG[source_dir]}" ;;
    *)       error "内部错误：未知 type=${CFG[type]}" ;;
  esac
  docs_install_seed_domain_schema
}

docs_install_seed_domain_schema() {
  local target="${CFG[docs_abs]}/ontology/schema.json"
  [[ ! -e "$target" ]] || return 0
  local template="${CFG[repo_root]}/agent/modules/knowledge/ontology/model/templates/schema-template.json"
  local meta="${CFG[repo_root]}/agent/modules/knowledge/ontology/model/schemas/schema.json"
  if [[ ! -f "$template" || ! -f "$meta" ]]; then
    warn "跳过领域 schema 种子：元库缺少 ontology/model 模板或 schema"
    return 0
  fi
  if [[ "${CFG[dry_run]}" == 1 ]]; then
    log "[dry-run] seed domain schema: $target"
    return 0
  fi
  run_python -B - "$template" "$meta" "$target" "${CFG[repo_dir]}" <<'PY'
import hashlib
import sys
from pathlib import Path
template, meta, target = (Path(value) for value in sys.argv[1:4])
repo_dir = sys.argv[4]
text = template.read_text(encoding="utf-8")
text = text.replace("{{REPO_DIR}}", repo_dir)
text = text.replace("{{META_SCHEMA_SHA256}}", hashlib.sha256(meta.read_bytes()).hexdigest())
target.parent.mkdir(parents=True, exist_ok=True)
tmp = target.with_name("." + target.name + ".tmp")
tmp.write_text(text, encoding="utf-8")
tmp.replace(target)
PY
  info "已初始化领域 schema 种子: $target"
}

# 路径已由纯预检验证；复用共享序列化规则，避免 writer 的实存目录要求。
docs_install_write_docsconfig() {
  local knowledge_type=''
  [[ "${CFG[scope]}" != knowledge ]] || knowledge_type="${CFG[type]}"
  if [[ "${CFG[dry_run]}" == 1 ]]; then
    printf 'Would write %s:\n' "${CFG[config_file]}"
    docsconfig_print_kv_block "${CFG[repo_dir]}" "${CFG[doc_dir]}" "$knowledge_type" "${CFG[agent_root]}" "${CFG[agent_dir]}"
    return 0
  fi
  mkdir -p "${CFG[target_dir]}"
  (
    umask 022
    docsconfig_print_kv_block "${CFG[repo_dir]}" "${CFG[doc_dir]}" "$knowledge_type" "${CFG[agent_root]}" "${CFG[agent_dir]}" >"${CFG[config_file]}"
  )
}
