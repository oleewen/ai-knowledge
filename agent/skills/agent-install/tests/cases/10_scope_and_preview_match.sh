#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
package module core/engineering/contracts
install_packages core/engineering/contracts
assert_dir_not_exists "$store/skills"
entry=modules/core/engineering/contracts/__init__.py
echo upstream >"$meta/agent/$entry"
install_packages demo
[[ ! -s "$store/$entry" ]]
"$TEST_PYTHON" -B - "$plan" "$fixture/applied" "$home" <<'PY'
import json, sys
from pathlib import Path
plan, applied = [json.loads(Path(p).read_bytes()) for p in sys.argv[1:3]]
assert plan["changes"] == applied["changes"]
assert all((Path(sys.argv[3]) / p).exists() for p in plan["changes"])
assert {r["name"] for r in plan["lock"]["roots"]} == {"demo", "core/engineering/contracts"}
PY
package skill new
preview --meta "$meta" --packages new
assert_contains .codex/skills/new "$plan"
assert_dir_not_exists "$ide/new"
echo edited >"$store/$entry"
reject preview --meta "$meta" --packages new
assert_contains 未选包内容变化 "$log"
pass "预览与落盘一致，保留旧根且新增技能可见"
