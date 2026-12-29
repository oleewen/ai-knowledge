#!/usr/bin/env bash
# 保留旧路径，直接调用或加载均不再提供批次写入函数。
echo "[ERROR] 旧批次写入已停用，请使用 kb-upgrade" >&2
return 2 2>/dev/null || exit 2
