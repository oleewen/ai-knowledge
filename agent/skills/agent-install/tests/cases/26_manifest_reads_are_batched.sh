#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"

FIXTURE="$(new_fake_home)"
trap 'rm -rf "$FIXTURE"' EXIT
REAL_PY="${AGENT_INSTALL_PYTHON:-${TEST_PYTHON:-python3}}"
WRAP="$FIXTURE/python-wrap"
LOG="$FIXTURE/python.log"
cat >"$WRAP" <<EOF
#!/usr/bin/env bash
printf '%s\n' "\$*" >>"$LOG"
exec "$REAL_PY" "\$@"
EOF
chmod +x "$WRAP"
: >"$LOG"
AGENT_INSTALL_PYTHON="$WRAP" run_agent_install "$FIXTURE" --scope=a --agents=cursor --dry-run >"$FIXTURE/out" 2>&1
manifest_reads="$(grep -c 'manifest.yaml' "$LOG" || true)"
[[ "$manifest_reads" -le 8 ]] || fail "清单读取未批量化，manifest.yaml 相关 Python 调用 ${manifest_reads} 次"
pass "dry-run 批量读取 distribution.include，避免按包反复拉起 Python"
