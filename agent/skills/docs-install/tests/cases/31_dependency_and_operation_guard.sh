#!/usr/bin/env bash
# 重装保留 dependency；不保留 DOC_DIR 操作历史；无操作记录可续办时不因旧式 journal 阻塞。
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
TMP_DIR="$(new_tmp_dir)"
ensure_test_agent_home "$TMP_DIR"
trap 'rm -rf "$TMP_DIR"' EXIT
PROJECT_DIR="$TMP_DIR/project"
DOCS_DIR="$PROJECT_DIR/docs"
OUT_FILE="$TMP_DIR/out"
mkdir -p "$DOCS_DIR"
git -C "$PROJECT_DIR" init -q
"$BASH" "$DOCS_INSTALL_SCRIPT" --type application --target "$DOCS_DIR" > "$OUT_FILE" 2>&1
cat >> "$DOCS_DIR/knowledge-links.yaml" <<'YAML'
  - type: dependency
    repository: "https://example.test/provider.git"
    path: "${WORK_SPACE}/provider"
    dir: "docs"
    name: "provider"
    label: "消费目标"
    target_layer: "system"
    entity_ids: ["SYS-A"]
YAML
# 旧式 DOC_DIR 操作目录若存在，重装应移出而非原位保留。
mkdir -p "$DOCS_DIR/governance/operations"
printf 'legacy: 1\n' > "$DOCS_DIR/governance/operations/old.yaml"
"$BASH" "$DOCS_INSTALL_SCRIPT" --type application --target "$DOCS_DIR" --force > "$OUT_FILE" 2>&1 || { cat "$OUT_FILE"; fail '重装应保留 dependency'; }
assert_contains 'SYS-A' "$DOCS_DIR/knowledge-links.yaml"
[[ ! -e "$DOCS_DIR/governance/operations/old.yaml" ]] || fail '重装不应原位保留 DOC_DIR 操作历史'
# An editor does not participate in flock; preserving a stale stash must not
# overwrite an edit made during template installation.
(
  source "$ROOT_DIR/agent/modules/core/foundation/scripts/docs-core.sh"
  source "$ROOT_DIR/agent/skills/docs-install/scripts/lib/install.sh"
  declare -A CFG=([docs_abs]="$DOCS_DIR" [dry_run]=0)
  docs_install_stash_knowledge_links
  printf '\n# external-edit\n' >> "$DOCS_DIR/knowledge-links.yaml"
  if docs_install_restore_knowledge_links > "$OUT_FILE" 2>&1; then fail '安装不能覆盖预读后外部编辑'; fi
  assert_contains 'external-edit' "$DOCS_DIR/knowledge-links.yaml"
)
# 无 journal 写入失败不留下 DOC_DIR 待办；不应以「未完成操作」挡住后续重装。
PYTHONPATH="$ROOT_DIR/agent/dev/tooling/tools" python3 -B - "$DOCS_DIR" <<'PYTHON'
import sys
from pathlib import Path
from unittest.mock import patch
from federation_write.operations import Plan
root=Path(sys.argv[1]); plan=Plan(root,[root],'interrupted')
plan.file(root/'knowledge-links.yaml','links: []\n')
with patch('federation_write.operations.apply_step',side_effect=OSError('disk')):
    try: plan.execute()
    except OSError: pass
assert plan.journal is None, 'governance 关闭后不得落操作记录'
PYTHON
"$BASH" "$DOCS_INSTALL_SCRIPT" --type application --target "$DOCS_DIR" --force > "$OUT_FILE" 2>&1 || { cat "$OUT_FILE"; fail '无操作记录时重装不应被未完成 journal 阻塞'; }
assert_contains 'SYS-A' "$DOCS_DIR/knowledge-links.yaml"
[[ ! -e "$DOCS_DIR/governance/operations" ]] || fail '重装后不应残留 DOC_DIR 操作目录'
pass '重装保留 dependency、不保留 DOC_DIR 操作历史；无 journal 不阻塞重装'
