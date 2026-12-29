#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../test-lib.sh"
fixture_setup
public_modules
package module knowledge/ontology/model '' contracts/glossary.md
package module knowledge/instance/contracts knowledge/ontology/model storage.md identity.md
package module knowledge/authoring/contracts '' write-as-fact.md
package skill demo knowledge/instance/contracts,knowledge/authoring/contracts
files=(ontology/model/contracts/glossary.md instance/contracts/storage.md instance/contracts/identity.md authoring/contracts/write-as-fact.md)
for file in "${files[@]}"; do
  path="$meta/agent/modules/knowledge/$file"
  mkdir -p "$(dirname "$path")"
  cp "$ROOT_DIR/agent/modules/knowledge/$file" "$path"
done
cp "$ROOT_DIR/agent/skills/routing.md" "$meta/agent/skills/"
install_packages
cmp "$meta/agent/skills/routing.md" "$store/skills/routing.md"
cmp <(echo 'WORK_SPACE=~') "$store/configs"
[[ ! -e "$home/.codex/configs" && ! -L "$home/.codex/configs" ]]
for file in "${files[@]}"; do cmp "$ROOT_DIR/agent/modules/knowledge/$file" "$store/modules/knowledge/$file"; done
assert_symlink_points_to "$ide/demo" "$store/skills/demo"
for old in scripts rules semantics layouts protocols knowledge references; do
  for root in "$store" "$home/.codex"; do [[ ! -e "$root/$old" && ! -L "$root/$old" ]]; done
done
pass "默认闭包交付知识契约，初始化工作区与路由且不创建历史目录"
