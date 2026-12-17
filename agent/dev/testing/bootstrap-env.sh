#!/usr/bin/env bash
# 创建仓内 .venv 并安装测试依赖；不改全局 Python。
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
source "$ROOT/agent/dev/testing/env.sh"
PYTHON="$(env_select_python)" || { echo '[FAIL] 需要 Python 3.10+' >&2; exit 1; }
VENV="$ROOT/.venv"
if [[ ! -x "$VENV/bin/python" ]]; then
  "$PYTHON" -m venv "$VENV"
fi
"$VENV/bin/python" -m pip install --upgrade pip
"$VENV/bin/python" -m pip install -r "$ROOT/agent/dev/testing/requirements.txt"
"$VENV/bin/python" -m pip check
"$VENV/bin/python" -B - <<'PY'
for name in ('yaml', 'pytest', 'hypothesis', 'rdflib', 'pyshacl', 'owlrl', 'pyparsing'):
    __import__(name)
PY
printf '[OK] 测试环境: %s\n' "$VENV"
