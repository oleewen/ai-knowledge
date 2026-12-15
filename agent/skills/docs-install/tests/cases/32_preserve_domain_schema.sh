#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"
TMP_DIR="$(new_tmp_dir)"
trap 'rm -rf "$TMP_DIR"' EXIT
ensure_test_agent_home "$TMP_DIR"
PROJECT="$TMP_DIR/project"
DOCS="$PROJECT/docs"
mkdir -p "$DOCS/ontology"
printf '{"ontology_id":"keep"}\n' > "$DOCS/ontology/schema.json"
printf 'links: []\n' > "$DOCS/knowledge-links.yaml"
before="$(sha256sum "$DOCS/ontology/schema.json" | cut -d' ' -f1)"
"$BASH" "$DOCS_INSTALL_SCRIPT" --scope knowledge --type application --target "$DOCS" --force >"$TMP_DIR/out" 2>&1 || { cat "$TMP_DIR/out"; fail '安装失败'; }
after="$(sha256sum "$DOCS/ontology/schema.json" | cut -d' ' -f1)"
[[ "$before" == "$after" ]] || fail '重装必须原位保留领域 schema'
pass 'docs-install 重装保留 ontology/schema.json'
