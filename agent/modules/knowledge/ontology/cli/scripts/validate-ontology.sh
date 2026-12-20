#!/usr/bin/env bash
# 独立可组合入口：kn-ontology 直接校验（Markdown + schema.json）。
# validate 只读。generate 只在 generate 分支运行。
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

PY="${KNOWLEDGE_PYTHON:-python3}"
SKILL="$SCRIPT_DIR"
GEN="$SKILL/generate.py"
VAL="$SKILL/validate.py"

if [ ! -f "$GEN" ] || [ ! -f "$VAL" ]; then
  echo "[NOT_RUN] ontology CLI: scripts 不存在" >&2
  exit 2
fi

if ! "$PY" -B -c "import rdflib, pyshacl, owlrl, pyparsing, yaml" >/dev/null 2>&1; then
  if [ -n "${DOCS_ONTOLOGY_JSON:-}" ]; then
    printf '%s\n' '{"status":"NOT_RUN","exit_code":2,"error_code":"DEPENDENCY_MISSING"}'
  else
    echo "[NOT_RUN] kn-ontology: rdflib/pyshacl/owlrl/pyparsing/PyYAML 未安装（见 modules/knowledge/ontology/cli/scripts/requirements.txt）" >&2
  fi
  exit 2
fi

COMMAND="${1:-validate}"
if [ "$COMMAND" = "generate" ]; then
  "$PY" -B "$GEN" "${@:2}"
  exit 0
fi
if [ "$COMMAND" != "validate" ]; then
  echo "[ERROR] validate-ontology.sh: 只接受 validate 或 generate" >&2
  exit 3
fi

# 聚合优先级：用法/配置/环境错误 3 最高，其次 FAIL 1，再次 UNVERIFIED/NOT_RUN 2。
# 之前的 max 聚合会让 FAIL + UNVERIFIED 退化为 2，掩盖失败。
SEEN_USAGE=0
SEEN_FAIL=0
SEEN_UNVERIFIED=0
for P in business product application data technical; do
  set +e
  "$PY" -B "$VAL" --perspective "$P"
  CODE=$?
  set -e
  case "$CODE" in
    0) ;;
    1) SEEN_FAIL=1 ;;
    2) SEEN_UNVERIFIED=1 ;;
    *) SEEN_USAGE=1 ;;
  esac
done

if [ "$SEEN_USAGE" -eq 1 ]; then
  exit 3
fi
if [ "$SEEN_FAIL" -eq 1 ]; then
  exit 1
fi
if [ "$SEEN_UNVERIFIED" -eq 1 ]; then
  exit 2
fi
exit 0
