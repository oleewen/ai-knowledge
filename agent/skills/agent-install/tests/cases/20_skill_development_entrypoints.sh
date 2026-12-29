#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
skills=(kn-agent kn-archive doc-merge doc-revise doc-simplify sdx-test)
for skill in "${skills[@]}"; do
  src="$ROOT_DIR/agent/skills/$skill"
  dest="$meta/agent/skills/$skill"
  mkdir -p "$dest/tests"
  assert_file_exists "$src/tests/test_skill_package.py"
  cat >"$dest/tests/test_skill_package.py" <<'PY'
import unittest
from pathlib import Path

class Skill(unittest.TestCase):
    def test_entry(self):
        root = Path(__file__).resolve().parents[1]
        self.assertIn("name: " + root.name, (root / "SKILL.md").read_text())
PY
  cp "$src/SKILL.md" "$dest/"
  case "$skill" in
    kn-agent) entry=scripts/agent.py ;;
    sdx-test) entry=scripts/testing.py ;;
    *) package skill "$skill"; continue ;;
  esac
  mkdir -p "$dest/scripts"
  cp "$src/$entry" "$dest/scripts/"
  package skill "$skill" '' "$entry"
done
names="$(IFS=,; echo "${skills[*]}")"
install_packages "$names"
for skill in "${skills[@]}"; do
  for dir in tests scripts; do assert_file_not_exists "$ide/$skill/$dir/test_skill_package.py"; done
done
echo private >"$ide/kn-agent/scripts/test_skill_package.py"
install_packages "$names"
assert_contains private "$ide/kn-agent/scripts/test_skill_package.py"
for file in kn-agent/scripts/agent.py sdx-test/scripts/testing.py; do cmp "$ROOT_DIR/agent/skills/$file" "$ide/$file"; done
pass "六技能研发入口不分发，重装保留私有同名文件及运行工具"
