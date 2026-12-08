#!/bin/sh
# 按本机当前硬件算 goxf-ci 资源上限：内存留 6G 给系统和 keepalive，CPU 留半个核。
# limits.sh show 只打印；limits.sh apply 用 systemctl set-property --runtime 套到正在跑的 goxf-ci（重启服务会重算）。
RESERVE_MB=6144
mem_mb=$(awk '/^MemTotal:/ {print int($2/1024)}' /proc/meminfo)
cpus=$(nproc)
max_mb=$((mem_mb - RESERVE_MB)); [ "$max_mb" -lt 2048 ] && max_mb=2048
high_mb=$((max_mb - 1024))
quota=$((cpus * 100 - 50)); [ "$quota" -lt 100 ] && quota=100
echo "核 $cpus 内存 ${mem_mb}M → MemoryHigh=${high_mb}M MemoryMax=${max_mb}M CPUQuota=${quota}%"
[ "$1" = apply ] && systemctl set-property --runtime goxf-ci.service MemoryHigh=${high_mb}M MemoryMax=${max_mb}M MemorySwapMax=0 CPUQuota=${quota}%
exit 0
