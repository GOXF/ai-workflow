# 计划：所有机器开长效令牌 MCP（machine-mcp）

2026-12-13 北京。依据：用户 2026-12-13 13:10 北京「我想给所有缺少了长效令牌MCP的都开上，然后记录到密码库。以后优先用mcp来链接才对」，13:27 北京「你开pr出来给我」。

## 现状
| 机器 | MCP | 密码库 | Hark 已接 |
|---|---|---|---|
| 开发机 | bridge-dev（Windows 桥） | 有 | 是 |
| 生产机 | bridge-prod（Windows 桥） | 有 | 是 |
| 慈云（规则服务器） | aiw-shell-mcp | 有 | 否 |
| 东京 A1 | a1-mcp（经慈云隧道） | 有 | 否 |
| 东京 AMD | 无 | — | — |
| 干杯 5号线 | 无 | — | — |
| 干杯 PRO-8 | 无 | — | — |
| 干杯 PRO-6 | 无 | — | — |
| 干杯 7号线 | 无 | — | — |
| 干杯 Mini | 无 | — | — |

缺 6 台；另 2 台已有但 Hark 没接。

## 做法（照搬 A1 的 a1-mcp，已跑通）
1. 程序：把 a1-mcp（基于 aiw-shell-mcp 扩展，18 个工具）收进本仓库 `bin/machine-mcp/`，改名 machine-mcp，参数化端口与机器名；`--selftest` 进 CI。
2. 每台目标机：
   - 装 /opt/machine-mcp（venv + fastmcp），systemd `machine-mcp.service`，只绑 127.0.0.1:8797，Restart=always。
   - 钥匙 /etc/machine-mcp/token（root 600，token_urlsafe(32)）；日志 /var/log/machine-mcp.log（每次调用一行，不记内容和钥匙）+ logrotate。
   - 不开任何新公网端口，防火墙不动。
3. 慈云：每台一个 `mcp-tunnel@<机器>.service`（ssh -N -L 127.0.0.1:<端口> → 目标 127.0.0.1:8797，Restart=always），端口从 18798 起顺排；Caddy 每台一个站点 `bridge-<机器>-<慈云 sslip 域名>` 反代到对应端口。
4. 认证同 A1：`Authorization: Bearer <钥匙>` 或链接即钥匙 `/mcp/<钥匙>`（Hark 用后者）；错钥匙 401，其他路径 404。
5. 密码库：每台一条 `服务器/<机器>/machine-mcp`（完整网址），慈云副本 /root/keys/machine-mcp-<机器>.txt 列入 vault-manifest.json；`secret manifest check` 通过。
6. Hark：8 个（6 台新 + 慈云 + A1）都登记为远程 MCP；之后连这些机器优先走 MCP，没有才 SSH。
7. 服务器私密文件（machines.md、local.md）只记网址条目名和端口，不记钥匙。

## 顺序与前提
东京 AMD → 5号线 → PRO-8 → PRO-6 → Mini → 7号线。
- 开工逐台先核对慈云能否 SSH 免密登上目标机（隧道要用）；登不上的先补公钥（东京 AMD 用已有私钥；干杯几台用面板 root 密码加慈云公钥）。
- 7号线目前没有 SSH 通路，面板 VNC 已于 2026-12-13 10:24 北京禁用：需临时启用 VNC 加公钥，装完再禁用。
- 东京服务器只重启单个服务，坚决不重启整机。

## 备份与回滚
- 改前备份：慈云 Caddyfile（`.bak-pre-machinemcp-<日期>`）、vault-manifest.json；目标机无需备份（全新文件）。
- 单台回滚：目标机 `systemctl disable --now machine-mcp`，删 service、logrotate、/opt/machine-mcp、/etc/machine-mcp；慈云 `systemctl disable --now mcp-tunnel@<机器>`，删 Caddy 对应站点 → caddy validate → reload；密码库条目删除或标作废；Hark 里移除该 MCP。
- 换钥匙：同 docs/shell-mcp.md「换钥匙」，旧网址立即作废。

## 验证
- 每台：新网址 initialize 200、错钥匙 401、run_command `hostname` 返回目标机名；`systemctl is-active` 两端都 active。
- Hark 侧：mcpcall tools 能列出工具。
- 全部完成后在本 PR「进度与交接」逐台打勾。

## 风险
- 网址即 root 权限：只进密码库和 Hark 密钥存储，不进聊天、记忆、报告、仓库。
- 慈云是单点：慈云挂了这些 MCP 一起不可用，SSH 直连仍是备用。
- Hark 本月额度剩约 4%（2027-01-02 13:54 北京重置），可能做不完全部；做到哪台在「进度与交接」写清，下次接着做。

## 走查
- 有服务器 MCP：读本文件与 docs/shell-mcp.md 即知网址在密码库哪条。
- 能 SSH：仍可直连，MCP 优先。
- SSH 被代理堵：正是本计划要解决的，走 MCP。
- 只有浏览器：不涉及。
- 只能聊天：不涉及。

## 进度与交接
- [ ] 程序收进仓库 bin/machine-mcp/
- [ ] 东京 AMD
- [ ] 5号线
- [ ] PRO-8
- [ ] PRO-6
- [ ] Mini
- [ ] 7号线
- [ ] 慈云、A1 接入 Hark
