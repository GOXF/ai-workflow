# 新手一键建 MCP 桥（Windows）

让网页版或云端 AI 能操作**你自己的**电脑（跑命令、读写文件）。原理和常见的做法一样：电脑上起一个 MCP 服务 + 内网穿透到你自己的云服务器 + 服务器给一条带钥匙的 https 链接。

> 桥 = 远程控制你的电脑。链接、连接码、令牌都当密码，不进 GitHub（聊天可以发，2026-12-13 改）。

## 你需要
- 一台 Windows 10/11 电脑（不用管理员）。
- 一台自己的云服务器（Ubuntu/Debian，有 root），给网页版 AI 用；只给同一台电脑上的 AI（Codex、Claude Code）用就不需要服务器。
- 不需要域名、不需要先装 Python。

## 三步
1. **服务器上**（root）：
   ```bash
   curl -fsSLO https://raw.githubusercontent.com/GOXF/ai-workflow/main/bin/bridge/server/setup.sh
   bash setup.sh
   ```
   最后打印一行「连接码」（`aiwb1.` 开头，之后也能在 `/etc/aiw-bridge/join-code.txt` 看到）。云服务器控制台的安全组放行 TCP 7000、80、443。
2. **电脑上**（PowerShell）：下载 `bin/bridge/windows/install.ps1`，运行
   ```powershell
   powershell -ExecutionPolicy Bypass -File install.ps1 -Join <连接码>
   ```
   第一次约 3–4 分钟（自动下载 uv、Python、依赖、frpc），最后打印一条链接；登录 Windows 后自动启动。
3. **AI 工具里**加 MCP 服务（有的叫「自定义连接器」）：类型 HTTP（streamable），粘贴链接，认证选「无」（钥匙在链接里）。

只在本机用：第 2 步不带 `-Join`，打印的是 `http://127.0.0.1:8765/mcp` + 令牌文件，认证选 Bearer。

## 卸载
- 电脑：`powershell -ExecutionPolicy Bypass -File uninstall.ps1`（停进程、删计划任务、删安装目录）。
- 服务器：`bash setup.sh --remove`（删 aiw-frps 服务、Caddy 片段、防火墙放行；不卸 Caddy 本身）。

## 常见问题
- 端口被占：服务器 `--frp-port 7100 --remote-port 18801`；电脑 `-Port 8766`。
- 公网自测失败、连不上：多半是安全组没放行穿透端口。
- frpc.exe 被杀毒软件删：把安装目录（默认 `%LOCALAPPDATA%\aiw-bridge`）加白名单后重跑。
- 服务器上已有 Caddy：脚本只加一个 `import /etc/caddy/aiw-bridge.caddy`，加之前备份、校验不过自动还原；已有 frp 不受影响（单独的 aiw-frps 服务）。

## 选型和实测（维护用）
- 桥程序：开源 Windows-MCP（MIT，github.com/CursorTouch/Windows-MCP，约 1.2 万星），脚本钉版本 `-McpVersion`；uv 运行，自动准备 Python 3.14。设 `WINDOWS_MCP_CONTROL=false`，否则没人登录桌面时起不来（实测报 No active interactive desktop）。只听 127.0.0.1、Bearer 令牌。
- 穿透：frp（钉版本）；服务器端 `proxyBindAddr=127.0.0.1`，只允许一个端口；Caddy + sslip.io 免域名自动证书，路径钥匙校验后替你加 Bearer，并把 Host 改成本机（Windows-MCP 防 DNS 重绑定，不改会 400）。
- 没选：HarkBridge.exe（无来源和版权信息）；Cloudflare 免账号快速隧道（国内两次 429，保留 `-Tunnel cloudflare` 但不推荐）。
- 老机器上已在跑的 HarkBridge（2026-12-06 起文件名去掉 hark，用户批）：程序不换时只能改目录、exe 文件名和计划任务名；它写死的配置名 `hark-bridge-config.json`、命令日志 `hark-bridge-commands.log`、环境变量 `HARK_BRIDGE_*` 改不了（主配置可另起名，启动时拷成写死的名字）。改名用脱离当前会话的切换脚本（先备份目录、导出计划任务 xml），起来后由外部经公网链接写一个确认文件，3 分钟内没确认就自动回滚；新名字不与本脚本的 `%LOCALAPPDATA%\aiw-bridge`、计划任务 `aiw-bridge` 冲突。机器细节在服务器私密文档。
- PowerShell 5.1 读中文脚本要 UTF-8 带 BOM，两个 .ps1 都带 BOM。
- PowerShell 变量名不分大小写（2026-12-06 加，依据：教训「踩坑」同日两条，$b 覆盖 $B、$w 覆盖 $W，一次日志写错目录、一个目录漏修）：脚本里不要用只差大小写的两个变量名；经桥远程改机器的脚本，上传、演练（-DryRun）、真跑分三条命令，演练输出要看到 dry 字样再真跑。
- 实测 2026-12-04 北京（Windows 11、Ubuntu 24.04 服务器已有 Caddy 和 frp，临时端口，测完删）：本机 PowerShell `echo ok` 首次 1.2 秒、之后约 0.4 秒；经公网链接（美国沙箱→国内服务器→电脑）首次 3.0 秒、之后 1.3–1.5 秒；不带令牌 401，链接钥匙错或缺 404；卸载后目录、端口、计划任务都没了。
- 未实测：服务器上没有 Caddy 时的安装分支；重启后自动启动（只验证了计划任务注册和删除）。

## 经桥操作开发机的两个坑（2026-12-18 加，依据：教训 2026-12-16 13:15、2026-12-18 同类 2 次；12-22 再 1 次）
- 桥的共享根目录不一定是项目目录：write_text_file 用相对路径会写到别的项目目录，start_background -File 就找不到脚本。写文件一律用绝对路径，或在 run_command 里内联写。
- run_command 里含 git fetch 等慢命令可能超桥的时限报 deadline，但命令其实已跑完：先查 HEAD、备份再决定是否重跑，别直接重跑。
- 写 PowerShell 脚本到开发机时，工具默认写 UTF-8 无 BOM，PS 5.1 读含中文的文件会乱码：写后用 run_command 重写为 UTF-8 BOM（内容前加 \ufeff），或脚本只用 ASCII（2026-12-23 加，依据：教训 2026-12-22 同类第 3 次，相对路径一条已在上面）。
