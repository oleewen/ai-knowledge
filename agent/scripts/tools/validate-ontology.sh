#!/usr/bin/env bash
# 独立可组合入口：docs-ontology 全视角 SHACL 校验。
# 逐视角 generate+validate，最后恢复全量 shapes.ttl（规范 TBox）。
# 轻量封装：不 source lib/bash.sh（避免 Bash 5+ 硬门；仅需 Python 3 + pyshacl/rdflib）。
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${KNOWLEDGE_PYTHON:-python3}"
SKILL="$SCRIPT_DIR/../../skills/docs-ontology/scripts"
GEN="$SKILL/generate.py"
VAL="$SKILL/validate.py"
if [ ! -f "$GEN" ] || [ ! -f "$VAL" ]; then
  echo "[NOT_RUN] docs-ontology: scripts 不存在" >&2
  exit 2
fi
if ! "$PY" -c "import pyshacl, rdflib" >/dev/null 2>&1; then
  echo "[NOT_RUN] docs-ontology: pyshacl/rdflib 未安装（见 docs-ontology/scripts/requirements.txt）" >&2
  exit 2
fi
STATUS=0
for P in business product application technical data; do
  "$PY" -B "$GEN" --perspective "$P" >/dev/null
  if ! "$PY" -B "$VAL" --perspective "$P"; then
    STATUS=1
  fi
done
# 恢复全量规范 TBox
"$PY" -B "$GEN" >/dev/null
exit "$STATUS"
