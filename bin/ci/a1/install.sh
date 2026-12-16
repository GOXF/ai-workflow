#!/bin/bash
# 东京 A1（ARM，Ubuntu 24.04）装编译机。root 跑：bash install.sh [分支，默认 main]
# 前提：令牌运行副本已放 /root/keys/github-pat.txt（600 root，从主服务器复制，库里条目 GitHub/github.com/GitHub-2026-11-29）。
# 不碰实例规格、不停 keepalive。卸载：bash /opt/goxf-ci/bin/ci/a1/uninstall.sh
set -euo pipefail
BRANCH=${1:-main}
SIZE=${CI_IMG_SIZE:-25G}
REPO=https://github.com/GOXF/ai-workflow.git
PRE=/root/ci-preinstall
[ "$(uname -m)" = aarch64 ] || { echo "只给 ARM（aarch64）用"; exit 1; }
[ -s /root/keys/github-pat.txt ] || { echo "缺 /root/keys/github-pat.txt"; exit 1; }

# 0. 记录装前状态（卸载对照用）
if [ ! -d $PRE ]; then
  mkdir -p $PRE && chmod 700 $PRE
  dpkg-query -W -f='${Package}\n' | sort > $PRE/packages.txt
  systemctl list-unit-files --no-legend > $PRE/units.txt
  cp /etc/fstab $PRE/fstab; df -h / > $PRE/df.txt; free -m > $PRE/free.txt; date -Is > $PRE/at.txt
fi

# 1. 系统包：clang/lld/llvm（cargo-xwin），编译机程序（.NET）要的库，构建常用
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q clang lld llvm build-essential pkg-config git curl ca-certificates jq unzip xz-utils \
  libicu74 libkrb5-3 zlib1g libssl3t64 liblttng-ust1t64 python3-venv > /dev/null
comm -13 $PRE/packages.txt <(dpkg-query -W -f='${Package}\n' | sort) > $PRE/added-packages.txt

# 2. 独立空间 /data/ci（稀疏镜像，上限 $SIZE）
mkdir -p /data/ci
if [ ! -f /data/ci.img ]; then truncate -s $SIZE /data/ci.img && mkfs.ext4 -q -m 0 /data/ci.img; fi
grep -q '^/data/ci.img ' /etc/fstab || echo '/data/ci.img /data/ci ext4 loop,nofail 0 2' >> /etc/fstab
systemctl daemon-reload
mountpoint -q /data/ci || mount /data/ci
id ci >/dev/null 2>&1 || useradd -r -m -d /data/ci/home -s /bin/bash ci
mkdir -p /data/ci/{cache,home,jobs} /data/ci/cache/{gopath,gocache,nuget}
chown ci:ci /data/ci/{cache,home,jobs} /data/ci/cache/*
[ -f /data/ci/config.json ] || echo '{}' > /data/ci/config.json
chmod 600 /data/ci/config.json

# 3. 调度程序：本仓库只读克隆（公开仓库，不用令牌）
[ -d /opt/goxf-ci/.git ] || git clone -q -b "$BRANCH" $REPO /opt/goxf-ci
chmod 755 /opt/goxf-ci
install -d -m 755 /etc/goxf-ci
[ -f /etc/goxf-ci/settings.json ] || install -m 644 /opt/goxf-ci/bin/ci/a1/settings.json /etc/goxf-ci/settings.json
install -m 644 /opt/goxf-ci/bin/ci/a1/goxf-ci.service /etc/systemd/system/goxf-ci.service
ln -sfn /opt/goxf-ci/bin/ci/a1/update.sh /usr/local/sbin/goxf-ci-update

# 4. 工具链（都在 /data/ci/cache，系统里只放 /usr/local/bin 的软链）
C=/data/ci/cache
asci() { runuser -u ci -- env HOME=/data/ci/home RUSTUP_HOME=$C/rustup CARGO_HOME=$C/cargo PATH=$C/cargo/bin:$C/go/bin:$C/node/bin:$C/dotnet:/usr/bin:/bin "$@"; }
# Rust + cargo-xwin（与主服务器同一套路径，项目流程不用改）
[ -x $C/cargo/bin/rustup ] || asci sh -c 'curl -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal --no-modify-path --default-toolchain stable'
asci rustup target add x86_64-pc-windows-msvc
[ -x $C/cargo/bin/cargo-xwin ] || asci cargo install --locked -q cargo-xwin
# Go
if [ ! -x $C/go/bin/go ]; then
  v=$(curl -sf 'https://go.dev/VERSION?m=text' | head -1)
  curl -sfL "https://go.dev/dl/$v.linux-arm64.tar.gz" | tar -xz -C $C && chown -R ci:ci $C/go
fi
# Node 22 + pnpm
if [ ! -x $C/node/bin/node ]; then
  f=$(curl -sf https://nodejs.org/dist/latest-v22.x/SHASUMS256.txt | awk '/linux-arm64.tar.xz/ {print $2}')
  mkdir -p $C/node && curl -sfL "https://nodejs.org/dist/latest-v22.x/$f" | tar -xJ -C $C/node --strip-components=1 && chown -R ci:ci $C/node
fi
[ -x $C/node/bin/pnpm ] || asci npm i -g -s --prefix $C/node pnpm@9
# .NET SDK 8（dotnet publish -r win-x64）
if [ ! -x $C/dotnet/dotnet ]; then
  curl -sfL https://dot.net/v1/dotnet-install.sh -o /tmp/dotnet-install.sh
  asci bash /tmp/dotnet-install.sh --channel 8.0 --install-dir $C/dotnet > /dev/null
fi
for b in $C/cargo/bin/{cargo,rustc,rustup,cargo-xwin} $C/go/bin/{go,gofmt} $C/node/bin/{node,npm,npx,pnpm,corepack} $C/dotnet/dotnet; do
  [ -e "$b" ] && ln -sfn "$b" /usr/local/bin/$(basename "$b")
done

# 5. 起服务
systemctl daemon-reload
systemctl enable --now goxf-ci
sleep 3; systemctl is-active goxf-ci; /opt/goxf-ci/bin/ci/a1/limits.sh show
echo "装好"
