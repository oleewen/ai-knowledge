#!/usr/bin/env bash
# 仅加载本包的路径、备份定位与复制原语。调用者决定授权和覆盖策略。
source "${BASH_SOURCE[0]%/*}/path.sh"
source "${BASH_SOURCE[0]%/*}/backup.sh"
source "${BASH_SOURCE[0]%/*}/copy.sh"
