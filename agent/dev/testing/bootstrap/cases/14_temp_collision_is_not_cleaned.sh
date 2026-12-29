#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"
FAKE_HOME="$(new_fake_home)"
trap 'rm -rf "$FAKE_HOME"' EXIT
mkdir -p "$FAKE_HOME/preexisting"
printf 'keep\n' >"$FAKE_HOME/preexisting/sentinel"
SOURCE="$ROOT_DIR"
SNAPSHOT="$FAKE_HOME/preexisting"
if HOME="$FAKE_HOME" GIT_REPO_URL="$SOURCE" GIT_REF=HEAD "${TEST_PYTHON:-python3}" -IB - "$ROOT_DIR/agent" "$SNAPSHOT" >"$FAKE_HOME/out" 2>&1 <<'PYTHON'
from pathlib import Path
import sys
sys.path.insert(0, sys.argv[1])
from bootstrap import clone
clone(Path(sys.argv[2]))
PYTHON
then
  fail '临时目录冲突时应拒绝覆盖'
fi
assert_contains 'FileExistsError' "$FAKE_HOME/out"
assert_contains 'keep' "$FAKE_HOME/preexisting/sentinel"
assert_dir_not_exists "$FAKE_HOME/.agents"
pass "临时目录冲突失败后不清理他人目录"
