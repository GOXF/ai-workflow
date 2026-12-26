#!/bin/bash
# 卸载 LLY 编译机：停 goxf-ci-build、删单元/设定/代码副本/目录/ci 用户、关掉并删 4G swap 文件。
# 不碰 goxf-ci（只派单调度）、规则 MCP、/data/ci、/swapfile。系统包默认留着（加 --purge-packages 删 added-packages.txt 里的）。
set -u
PRE=/root/ci-preinstall-lly
systemctl disable --now goxf-ci-build 2>/dev/null
rm -f /etc/systemd/system/goxf-ci-build.service /etc/goxf-ci/build.json /etc/goxf-ci/build-config.json; systemctl daemon-reload
rm -rf /opt/goxf-build /data/ci-build
userdel ci 2>/dev/null
swapoff /swapfile-ci 2>/dev/null; sed -i '\#^/swapfile-ci #d' /etc/fstab; rm -f /swapfile-ci
rm -rf /opt/douyin-console/current/runtime/packages /opt/douyin-console/README-LLY-CI.txt; rmdir -p /opt/douyin-console/current/runtime 2>/dev/null
if [ "${1:-}" = --purge-packages ] && [ -s $PRE/added-packages.txt ]; then
  xargs -a $PRE/added-packages.txt apt-get purge -y -q && apt-get autoremove -y -q
fi
systemctl is-active goxf-ci; free -h
echo "已卸载（GitHub 上残留的离线 lly-* 编译机由 reap 或手动删）"
