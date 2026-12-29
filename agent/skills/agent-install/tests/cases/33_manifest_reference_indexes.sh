#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
for skill in agent-install sdd; do
  src="$ROOT_DIR/agent/skills/$skill"
  dest="$meta/agent/skills/$skill"
  mkdir -p "$dest"
  cp -R "$src/SKILL.md" "$src/references" "$dest/"
  package skill "$skill" '' references
done
for phase in fresh upgrade; do
  if [[ $phase == upgrade ]]; then
    echo revision >>"$meta/agent/skills/sdd/references/README.md"
  fi
  install_packages agent-install,sdd
  for skill in agent-install sdd; do
    refs="$ide/$skill/references"
    cmp "$meta/agent/skills/$skill/references/README.md" "$refs/README.md"
    while IFS= read -r link; do
      assert_file_exists "$refs/${link%%#*}"
      if [[ "$link" == *#* ]]; then assert_contains "## ${link#*#}" "$refs/${link%%#*}"; fi
    done < <(sed -nE 's/.*\]\(([^)]+)\).*/\1/p' "$refs/README.md")
  done
done
echo user >>"$ide/sdd/references/README.md"
echo upstream >>"$meta/agent/skills/sdd/references/README.md"
preview --meta "$meta" --packages sdd
reject apply --meta "$meta" --packages sdd --approve "$(approval)"
assert_contains user "$ide/sdd/references/README.md"
pass "两个真实引用索引及锚点随源更新，外改不得覆盖"
