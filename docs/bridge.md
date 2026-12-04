# 新手一键建 MCP 桥（草稿，#进行中）

目标：新手在**自己的**电脑或服务器上，运行一个脚本就得到一个 MCP 桥（AI 能经它跑命令、读写文件），不用懂穿透、反代、证书。先做 Windows。

## 选型
- 桥程序：开源 Windows-MCP（MIT，github.com/CursorTouch/Windows-MCP，约 1.2 万星，持续更新），版本钉死在脚本参数 `-McpVersion`。
  - 用 uv 运行，uv 自动准备 Python 3.14，新手不用先装 Python。
  - 关掉「鼠标键盘协调」（`WINDOWS_MCP_CONTROL=false`）：否则没人登录桌面时起不来（实测报 No active interactive desktop）。
  - 只听 127.0.0.1，Bearer 令牌认证。
- 没选：HarkBridge.exe（无来源和版权信息，不宜分发）；其他候选星数太少或要先装 Node。

## 脚本
- `bin/bridge/windows/install.ps1`：装 uv → 生成令牌（只当前用户可读）→ 写 start.ps1 → 可选登录后自启（当前用户计划任务，不要管理员）→ 启动并自测 → 打印地址和令牌位置。全部文件在一个目录（默认 `%LOCALAPPDATA%\aiw-bridge`）。
- `bin/bridge/windows/uninstall.ps1`：删计划任务、停该目录的进程、删目录。
- PowerShell 5.1 读中文脚本要 UTF-8 带 BOM，两个 .ps1 都带 BOM。

## 实测（2026-12-04 北京，Windows 11 NT 10.0.26300，临时目录，测完删）
- 全新目录装 uv、拉 Python 和依赖：约 3 分钟内自测通过。
- 工具 21 个（PowerShell、FileSystem、Process、Registry 等）；PowerShell `echo ok` 首次 1.2 秒，之后 0.35–0.42 秒；不带令牌 401。
- Cloudflare 免费快速隧道：两次都 `429`（被限流），国内网络不可靠，不作默认。

## 待做（等用户定）
- 公网访问：推荐 frp 连新手自己的服务器 + Caddy + sslip.io（免域名自动 HTTPS），另写服务器端一键脚本；需要一台测试服务器实测。
- 接入说明：每种 AI 工具怎么填地址和令牌。
