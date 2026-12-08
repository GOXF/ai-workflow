#!/bin/bash
# 卸载东京 A1 编译机：停服务、卸下并删 /data/ci（含工具链缓存）、删 ci 用户和软链。系统包默认留着（列表在 /root/ci-preinstall/added-packages.txt，
# 要删加参数 --purge-packages）。不碰 keepalive、不碰实例。
set -u
systemctl disable --now goxf-ci 2>/dev/null
rm -f /etc/systemd/system/goxf-ci.service /usr/local/sbin/goxf-ci-update; systemctl daemon-reload
for b in cargo rustc rustup cargo-xwin go gofmt node npm npx pnpm corepack dotnet; do
  [ -L /usr/local/bin/$b ] && case "$(readlink /usr/local/bin/$b)" in /data/ci/*) rm -f /usr/local/bin/$b;; esac
done
umount /data/ci 2>/dev/null; sed -i '\#^/data/ci.img #d' /etc/fstab
rm -f /data/ci.img; rmdir /data/ci /data 2>/dev/null
userdel ci 2>/dev/null
rm -rf /etc/goxf-ci /opt/goxf-ci
if [ "${1:-}" = --purge-packages ] && [ -s /root/ci-preinstall/added-packages.txt ]; then
  xargs -a /root/ci-preinstall/added-packages.txt apt-get purge -y -q && apt-get autoremove -y -q
fi
echo "已卸载（令牌运行副本 /root/keys/github-pat.txt 留着，不用就 rm）"
