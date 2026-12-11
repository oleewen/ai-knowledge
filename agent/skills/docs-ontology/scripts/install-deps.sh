#!/usr/bin/env bash
# 安装 docs-ontology 运行时依赖（固定版本，见 requirements.txt）。
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${KNOWLEDGE_PYTHON:-python3}"
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "[FAIL] 未找到 ${PY}（需 Python 3）" >&2
  exit 1
fi
echo "[INFO] 安装 docs-ontology 依赖（${PY}）..."
"$PY" -m pip install --quiet -r "$SCRIPT_DIR/requirements.txt"
"$PY" -c 'import rdflib, pyshacl, owlrl, pyparsing, yaml; print("[OK] rdflib={} pyshacl={} owlrl={} pyparsing={} PyYAML={}".format(rdflib.__version__, pyshacl.__version__, owlrl.__version__, pyparsing.__version__, yaml.__version__))'
