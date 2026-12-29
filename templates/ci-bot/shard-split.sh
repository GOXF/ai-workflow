#!/usr/bin/env bash
# 按行切片：stdin 每行一项（测试文件、包名、页面…），输出第 K 片（共 N 片）的项。
# 稳定切法：按名字 cksum 取模，增删一项只影响少量归属。用法：shard-split.sh K N < list
set -euo pipefail
k=${1:?片号 K（从 1 起）}; n=${2:?总片数 N}
while IFS= read -r line; do
  [ -z "$line" ] && continue
  h=$(printf '%s' "$line" | cksum | cut -d' ' -f1)
  [ $(( h % n + 1 )) -eq "$k" ] && printf '%s\n' "$line"
done
exit 0
