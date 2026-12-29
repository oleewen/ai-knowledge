#!/usr/bin/env bash
set -euo pipefail
TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$TEST_DIR/../test-lib.sh"
FAKE_HOME="$(new_fake_home)"
trap 'rm -rf "$FAKE_HOME"' EXIT
SOURCE="$FAKE_HOME/source"
SNAPSHOT="$FAKE_HOME/snapshot"
git clone --quiet --local "$ROOT_DIR" "$SOURCE"
rm "$SOURCE/README.md"
printf 'local addition\n' >"$SOURCE/local-note"
HOME="$FAKE_HOME" GIT_REPO_URL="$SOURCE" GIT_REF=HEAD "${TEST_PYTHON:-python3}" -IB - "$ROOT_DIR/agent" "$SNAPSHOT" <<'PYTHON'
from pathlib import Path
import sys
sys.path.insert(0, sys.argv[1])
from bootstrap import clone
clone(Path(sys.argv[2]))
PYTHON
assert_file_not_exists "$SNAPSHOT/README.md"
assert_contains 'local addition' "$SNAPSHOT/local-note"
assert_dir_exists "$SNAPSHOT/.git"
[[ "$(git -C "$SNAPSHOT" rev-parse HEAD)" == "$(git -C "$SOURCE" rev-parse HEAD)" ]] \
  || fail '快照应保留 HEAD'
pass "无 rsync 的本地快照保留未提交删除和新增，并保留 Git 元数据"
