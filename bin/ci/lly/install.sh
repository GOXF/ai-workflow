#!/bin/bash
# LLY（x86_64，2 核 1.9G）装编译机：第二个调度实例 goxf-ci-build（role secondary，一次只跑 1 个任务），
# 和只派单的 goxf-ci（primary，max 0）分开：各自 cgroup、各自目录，编译机吃满内存也不拖垮调度和规则 MCP。
# root 跑：bash install.sh。卸载：bash uninstall.sh。2026-12-26 北京，用户 18:20「按这个装」。
# 前提：/opt/goxf-sched（只派单调度的代码副本）、/root/keys/github-pat.txt（600 root）、/data/ci/config.json 已在。
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
PRE=/root/ci-preinstall-lly
BASE=/data/ci-build
[ "$(uname -m)" = x86_64 ] || { echo "只给 x86_64 用"; exit 1; }
[ -s /root/keys/github-pat.txt ] || { echo "缺 /root/keys/github-pat.txt"; exit 1; }
[ -f /opt/goxf-sched/dispatch.py ] || { echo "缺 /opt/goxf-sched"; exit 1; }

# 0. 装前状态（卸载对照用）
if [ ! -f $PRE/packages.txt ]; then
  mkdir -p $PRE && chmod 700 $PRE
  dpkg-query -W -f='${Package}\n' | sort > $PRE/packages.txt
  systemctl list-unit-files --no-legend > $PRE/units.txt
  cp /etc/fstab $PRE/fstab; df -h / > $PRE/df.txt; free -m > $PRE/free.txt; swapon --show > $PRE/swapon.txt; date -Is > $PRE/at.txt
fi

# 1. swap 加 4G（共 6G）：门槛 NODE_OPTIONS=4096 靠 swap 撑
if [ ! -e /swapfile-ci ]; then fallocate -l 4G /swapfile-ci; chmod 600 /swapfile-ci; mkswap /swapfile-ci >/dev/null; fi
swapon --show=NAME --noheadings | grep -qx /swapfile-ci || swapon /swapfile-ci
grep -q '^/swapfile-ci ' /etc/fstab || echo '/swapfile-ci none swap sw 0 0' >> /etc/fstab

# 2. 系统包（编译机程序 .NET 要的库；其余 Ubuntu 24.04 已有）
export DEBIAN_FRONTEND=noninteractive
dpkg -s liblttng-ust1t64 >/dev/null 2>&1 || apt-get install -y -q liblttng-ust1t64 >/dev/null
comm -13 $PRE/packages.txt <(dpkg-query -W -f='${Package}\n' | sort) > $PRE/added-packages.txt

# 3. 用户和目录（不用 /data/ci：那是只派单调度的目录，它启动时会清 jobs）
id ci >/dev/null 2>&1 || useradd -r -m -d $BASE/home -s /bin/bash ci
mkdir -p $BASE/{cache,home,jobs}
chown ci:ci $BASE/{cache,home,jobs}

# 4. 调度代码：复制 /opt/goxf-sched，BASE 改成可由环境变量 GOXF_CI_BASE 指定
install -d -m 755 /opt/goxf-build
cp -a /opt/goxf-sched/*.py /opt/goxf-build/
sed -i 's#^BASE = "/data/ci"$#BASE = os.environ.get("GOXF_CI_BASE", "/data/ci")   \# LLY 编译机实例用 /data/ci-build（2026-12-26）#' /opt/goxf-build/dispatch.py
grep -q 'GOXF_CI_BASE' /opt/goxf-build/dispatch.py || { echo "BASE 补丁没打上"; exit 1; }
install -d -m 755 /etc/goxf-ci
[ -f /etc/goxf-ci/build.json ] || install -m 644 "$HERE/build.json" /etc/goxf-ci/build.json
# 本实例自己的私密配置：只放 label_needs（从 /data/ci/config.json 抄，goxf-a1 改按 linux+arm64 算：那些任务要 A1 的工具链）
[ -f /etc/goxf-ci/build-config.json ] || python3 - <<'PY'
import json
c = json.load(open("/data/ci/config.json"))
ln = dict(c.get("label_needs", {})); ln["goxf-a1"] = ["linux", "arm64"]
json.dump({"label_needs": ln}, open("/etc/goxf-ci/build-config.json", "w"), ensure_ascii=False, indent=2)
PY
chmod 644 /etc/goxf-ci/build-config.json
install -m 644 "$HERE/goxf-ci-build.service" /etc/systemd/system/goxf-ci-build.service

# 5. 起服务（不重启 goxf-ci）
systemctl daemon-reload
systemctl enable --now goxf-ci-build
sleep 5; systemctl is-active goxf-ci-build goxf-ci
echo "装好"
