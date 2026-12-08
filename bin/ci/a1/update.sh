#!/bin/sh
# 更新东京上的调度程序（/opt/goxf-ci 是本仓库的只读克隆）：拉当前分支，有任务在跑就不重启、下次再来。
set -e
cd /opt/goxf-ci
old=$(git rev-parse HEAD)
git pull -q --ff-only
new=$(git rev-parse HEAD)
[ "$old" = "$new" ] && { echo "没有新提交"; exit 0; }
if pgrep -f Runner.Listener >/dev/null; then echo "有任务在跑，已拉到 ${new%${new#???????}}，空闲后再 systemctl restart goxf-ci"; exit 0; fi
systemctl restart goxf-ci && echo "已更新到 ${new%${new#???????}} 并重启"
