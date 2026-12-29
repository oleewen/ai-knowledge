#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
public_modules
for i in {1..10}; do package skill "sample-$i"; done
cat >"$fixture/python-wrap" <<'WRAP'
#!/usr/bin/env bash
echo "$*" >>"$HOME/calls"
exec "$TEST_PYTHON" "$@"
WRAP
chmod +x "$fixture/python-wrap"
AGENT_INSTALL_PYTHON="$fixture/python-wrap" preview --meta "$meta"
[[ "$(wc -l <"$HOME/calls")" -eq 1 ]]
assert_contains install.py "$HOME/calls"
for i in {1..10}; do assert_contains "skills/sample-$i/" "$plan"; done
pass "多包预览只启动一次入口解释器"
