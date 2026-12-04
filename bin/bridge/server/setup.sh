#!/usr/bin/env bash
# 新手一键建 MCP 桥：服务器端（Ubuntu/Debian，root）。
# 在你自己的云服务器上跑一次：装 frps（内网穿透服务端）和 Caddy（自动 HTTPS），
# 用 sslip.io 免域名拿证书，最后打印一行「连接码」，拿到电脑上给 install.ps1 -Join 用。
#
#   bash setup.sh                 # 默认穿透端口 7000、桥端口 18800
#   bash setup.sh --frp-port 7100 --remote-port 18899 --name test
#   bash setup.sh --remove        # 卸载本脚本加的东西（不卸 Caddy 本身）
#
# 安全：链接里带钥匙，等于你电脑的遥控器，别发到聊天和公开地方。
set -euo pipefail

FRP_VER=0.72.0
FRP_PORT=7000
REMOTE_PORT=18800
NAME=bridge
REMOVE=0
while [ $# -gt 0 ]; do
  case "$1" in
    --frp-port) FRP_PORT=$2; shift 2;;
    --remote-port) REMOTE_PORT=$2; shift 2;;
    --name) NAME=$2; shift 2;;
    --frp-version) FRP_VER=$2; shift 2;;
    --remove) REMOVE=1; shift;;
    *) echo "不认识的参数：$1"; exit 2;;
  esac
done
[ "$(id -u)" = 0 ] || { echo "请用 root 运行"; exit 1; }
ST=/etc/aiw-bridge
CADDY_SNIP=/etc/caddy/aiw-bridge.caddy
IMPORT_LINE="import $CADDY_SNIP"
say() { echo "[aiw-bridge] $*"; }

if [ "$REMOVE" = 1 ]; then
  systemctl disable --now aiw-frps 2>/dev/null || true
  rm -f /etc/systemd/system/aiw-frps.service; systemctl daemon-reload
  if [ -f /etc/caddy/Caddyfile ] && grep -qxF "$IMPORT_LINE" /etc/caddy/Caddyfile; then
    sed -i "\#^${IMPORT_LINE}\$#d" /etc/caddy/Caddyfile
    rm -f "$CADDY_SNIP"; systemctl reload caddy
  fi
  if [ -f $ST/env ]; then . $ST/env; command -v ufw >/dev/null && ufw delete allow "$FRP_PORT/tcp" >/dev/null 2>&1 || true; fi
  rm -rf $ST /usr/local/bin/aiw-frps
  say "已卸载"; exit 0
fi

port_busy() { ss -ltn | awk '{print $4}' | grep -qE "[:.]$1\$"; }
if [ ! -f $ST/env ]; then
  port_busy "$FRP_PORT" && { echo "端口 $FRP_PORT 已被占用，换一个：--frp-port 7100"; exit 1; }
  port_busy "$REMOTE_PORT" && { echo "端口 $REMOTE_PORT 已被占用，换一个：--remote-port 18801"; exit 1; }
fi

# 公网 IP → 免域名 HTTPS 地址
IP=$(curl -4 -fsS --max-time 10 https://api.ipify.org || curl -4 -fsS --max-time 10 https://ifconfig.me)
[[ "$IP" =~ ^[0-9.]+$ ]] || { echo "拿不到公网 IP"; exit 1; }
DOMAIN="$NAME.${IP//./-}.sslip.io"

# 1. 令牌（只在第一次生成，重跑沿用）
mkdir -p $ST; chmod 700 $ST
if [ ! -f $ST/env ]; then
  cat > $ST/env <<EOF
FRP_PORT=$FRP_PORT
REMOTE_PORT=$REMOTE_PORT
FRP_TOKEN=$(openssl rand -hex 24)
BRIDGE_TOKEN=$(openssl rand -hex 24)
LINK_KEY=$(openssl rand -hex 20)
EOF
  chmod 600 $ST/env
fi
. $ST/env

# 2. frps（独立服务 aiw-frps，不碰已有的 frp）
if [ ! -x /usr/local/bin/aiw-frps ]; then
  say "下载 frp $FRP_VER ..."
  t=$(mktemp -d)
  curl -fsSL "https://github.com/fatedier/frp/releases/download/v${FRP_VER}/frp_${FRP_VER}_linux_amd64.tar.gz" | tar xz -C "$t"
  install -m 755 "$t/frp_${FRP_VER}_linux_amd64/frps" /usr/local/bin/aiw-frps; rm -rf "$t"
fi
cat > $ST/frps.toml <<EOF
bindPort = $FRP_PORT
auth.method = "token"
auth.token = "$FRP_TOKEN"
proxyBindAddr = "127.0.0.1"
allowPorts = [{ single = $REMOTE_PORT }]
EOF
chmod 600 $ST/frps.toml
cat > /etc/systemd/system/aiw-frps.service <<EOF
[Unit]
Description=aiw-bridge frps
After=network-online.target
[Service]
ExecStart=/usr/local/bin/aiw-frps -c $ST/frps.toml
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload; systemctl enable --now aiw-frps >/dev/null 2>&1; systemctl restart aiw-frps
command -v ufw >/dev/null && ufw status | grep -q "Status: active" && ufw allow "$FRP_PORT/tcp" >/dev/null

# 3. Caddy（没有就装官方源），只加一个独立片段
if ! command -v caddy >/dev/null; then
  say "安装 Caddy ..."
  apt-get update -qq && apt-get install -y -qq debian-keyring debian-archive-keyring apt-transport-https curl gnupg >/dev/null
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -qq && apt-get install -y -qq caddy >/dev/null
  echo > /etc/caddy/Caddyfile
fi
# 只补没放行的端口；已有的规则不重写（重写会冲掉原注释，实测踩过）
if command -v ufw >/dev/null && ufw status | grep -q "Status: active"; then
  for p in 80 443; do ufw status | grep -qE "^$p(/tcp)? +ALLOW" || ufw allow "$p/tcp" >/dev/null; done
fi
cat > $CADDY_SNIP <<EOF
$DOMAIN {
	handle_path /$LINK_KEY/* {
		reverse_proxy 127.0.0.1:$REMOTE_PORT {
			# 桥只认本机来的 Host（防 DNS 重绑定），转发时改成本机
			header_up Host 127.0.0.1:$REMOTE_PORT
			header_up Authorization "Bearer $BRIDGE_TOKEN"
		}
	}
	handle {
		respond 404
	}
}
EOF
chmod 640 $CADDY_SNIP; chgrp caddy $CADDY_SNIP 2>/dev/null || true
cp /etc/caddy/Caddyfile $ST/Caddyfile.bak
grep -qxF "$IMPORT_LINE" /etc/caddy/Caddyfile || echo "$IMPORT_LINE" >> /etc/caddy/Caddyfile
if ! caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null 2>&1; then
  cp $ST/Caddyfile.bak /etc/caddy/Caddyfile; echo "Caddy 配置校验失败，已还原"; exit 1
fi
systemctl reload caddy

# 4. 连接码：电脑上 install.ps1 -Join 用
CODE="aiwb1.$(printf '{"s":"%s","p":%s,"r":%s,"t":"%s","b":"%s","u":"https://%s/%s/mcp"}' "$IP" "$FRP_PORT" "$REMOTE_PORT" "$FRP_TOKEN" "$BRIDGE_TOKEN" "$DOMAIN" "$LINK_KEY" | base64 -w0)"
echo "$CODE" > $ST/join-code.txt; chmod 600 $ST/join-code.txt
echo
echo "========== 服务器端好了 =========="
echo "下一步：在你的 Windows 电脑上运行"
echo "  powershell -ExecutionPolicy Bypass -File install.ps1 -Join <连接码>"
echo "连接码（当密码用，只给自己的电脑）：$CODE"
echo "注意：云服务器控制台的安全组也要放行 TCP $FRP_PORT、80、443。"
