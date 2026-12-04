<#
新手一键建 MCP 桥（Windows 10/11，不需要管理员）。
做的事：
  1. 装 uv（已有就跳过）；uv 自动准备 Python。
  2. 用开源的 Windows-MCP（MIT，github.com/CursorTouch/Windows-MCP）起一个 MCP 服务，只听本机端口，带随机令牌。
  3. 可选：用 Cloudflare 免费快速隧道把它变成一条 https 地址（不用服务器、不用域名、不开端口）。
  4. 可选：登录后自动启动（当前用户的计划任务）。
  5. 自测一次，最后打印「地址 + 令牌」。
全部文件都在 -Dir 一个目录里；卸载见 uninstall.ps1。

用法（在 PowerShell 里）：
  powershell -ExecutionPolicy Bypass -File install.ps1                 # 本机 + 快速隧道 + 开机自启
  powershell -ExecutionPolicy Bypass -File install.ps1 -Tunnel none    # 只在本机用（本机的 AI 工具）
#>
param(
  [int]$Port = 8765,
  [string]$Dir = "$env:LOCALAPPDATA\aiw-bridge",
  [ValidateSet('cloudflare', 'none')][string]$Tunnel = 'cloudflare',
  [string]$McpVersion = '0.9.1',
  [switch]$NoAutostart,
  [switch]$NoStart
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

function Say($m) { Write-Host "[aiw-bridge] $m" }

# 端口被别的程序占了就停
if (-not $NoStart) {
  $busy = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
  if ($busy) { throw "端口 $Port 已被占用，换一个：-Port 8766" }
}

New-Item -ItemType Directory -Force -Path $Dir, "$Dir\bin", "$Dir\logs" | Out-Null

# 1. uv：装进本目录，缓存、Python 也放本目录，删目录即卸干净
$env:UV_CACHE_DIR = "$Dir\uv-cache"
$env:UV_PYTHON_INSTALL_DIR = "$Dir\python"
$env:UV_TOOL_DIR = "$Dir\uv-tools"
$uvx = "$Dir\bin\uvx.exe"
if (-not (Test-Path $uvx)) {
  Say '安装 uv ...'
  $env:UV_INSTALL_DIR = "$Dir\bin"
  $env:UV_NO_MODIFY_PATH = '1'
  Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
  if (-not (Test-Path $uvx)) { throw "uv 安装失败：没找到 $uvx" }
}

# 2. 令牌：只存本机文件，仅当前用户可读
$keyFile = "$Dir\token.txt"
if (-not (Test-Path $keyFile)) {
  $bytes = New-Object byte[] 24
  [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
  -join ($bytes | ForEach-Object { $_.ToString('x2') }) | Set-Content -NoNewline -Encoding ascii $keyFile
  icacls $keyFile /inheritance:r /grant:r "$($env:USERNAME):(R,W)" | Out-Null
}

# 3. Cloudflare 快速隧道程序
if ($Tunnel -eq 'cloudflare' -and -not (Test-Path "$Dir\bin\cloudflared.exe")) {
  Say '下载 cloudflared ...'
  Invoke-WebRequest 'https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe' -OutFile "$Dir\bin\cloudflared.exe"
}

# 4. 启动脚本（开机自启也调它）
$start = @"
`$ErrorActionPreference = 'Continue'
`$env:UV_CACHE_DIR = '$Dir\uv-cache'
`$env:UV_PYTHON_INSTALL_DIR = '$Dir\python'
`$env:UV_TOOL_DIR = '$Dir\uv-tools'
`$env:ANONYMIZED_TELEMETRY = 'false'
# 关掉「抢鼠标键盘」协调：没人登录桌面（锁屏、远程断开、后台运行）时也能起来；命令和文件工具不受影响
`$env:WINDOWS_MCP_CONTROL = 'false'
`$key = Get-Content -Raw '$keyFile'
Start-Process -WindowStyle Hidden -FilePath '$uvx' -ArgumentList 'windows-mcp@$McpVersion','serve','--transport','streamable-http','--host','127.0.0.1','--port','$Port','--auth-key',`$key -RedirectStandardOutput '$Dir\logs\mcp.out' -RedirectStandardError '$Dir\logs\mcp.err'
if ('$Tunnel' -eq 'cloudflare') {
  Start-Process -WindowStyle Hidden -FilePath '$Dir\bin\cloudflared.exe' -ArgumentList 'tunnel','--no-autoupdate','--url','http://127.0.0.1:$Port' -RedirectStandardOutput '$Dir\logs\tunnel.out' -RedirectStandardError '$Dir\logs\tunnel.err'
}
"@
Set-Content -Encoding UTF8 "$Dir\start.ps1" $start

if (-not $NoAutostart) {
  $act = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$Dir\start.ps1`""
  $trg = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
  Register-ScheduledTask -TaskName 'aiw-bridge' -Action $act -Trigger $trg -Force | Out-Null
  Say '已设登录后自动启动（计划任务 aiw-bridge）'
}

if ($NoStart) { Say "已安装，未启动。启动：powershell -File `"$Dir\start.ps1`""; return }

# 5. 启动并自测
Remove-Item "$Dir\logs\*" -ErrorAction SilentlyContinue
& powershell -NoProfile -ExecutionPolicy Bypass -File "$Dir\start.ps1"
Say '启动中（第一次要下载 Python 和依赖，可能要几分钟）...'
$key = Get-Content -Raw $keyFile
$body = '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"aiw-selftest","version":"1"}}}'
$hdr = @{ Authorization = "Bearer $key"; Accept = 'application/json, text/event-stream' }
$ok = $false
for ($i = 0; $i -lt 120 -and -not $ok; $i++) {
  Start-Sleep 5
  try {
    $r = Invoke-WebRequest -UseBasicParsing -Method Post -Uri "http://127.0.0.1:$Port/mcp" -Headers $hdr -ContentType 'application/json' -Body $body -TimeoutSec 10
    if ($r.StatusCode -eq 200) { $ok = $true }
  } catch { }
}
if (-not $ok) { throw "自测失败：10 分钟内服务没起来，看 $Dir\logs\mcp.err" }
Say '本机自测通过'

$url = "http://127.0.0.1:$Port/mcp"
if ($Tunnel -eq 'cloudflare') {
  $pub = $null
  for ($i = 0; $i -lt 30 -and -not $pub; $i++) {
    Start-Sleep 2
    $log = Get-Content -Raw "$Dir\logs\tunnel.err" -ErrorAction SilentlyContinue
    if ($log -match 'https://[a-z0-9-]+\.trycloudflare\.com') { $pub = $Matches[0] }
  }
  if (-not $pub) { throw "隧道没拿到地址，看 $Dir\logs\tunnel.err" }
  $url = "$pub/mcp"
  Set-Content -Encoding ascii "$Dir\url.txt" $url
}

Write-Host ''
Write-Host '========== 桥已就绪 =========='
Write-Host "地址：$url"
Write-Host "令牌：$Dir\token.txt 里那一行（当密码用，别发到聊天里）"
Write-Host '在 AI 工具里加 MCP 服务：类型选 HTTP（streamable），填地址，认证选 Bearer 令牌。'
if ($Tunnel -eq 'cloudflare') { Write-Host '注意：快速隧道的地址每次重启都会变，重启后看 url.txt。' }
