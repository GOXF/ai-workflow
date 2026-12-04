<#
卸载 install.ps1 装的桥：停进程、删计划任务、删目录。
  powershell -ExecutionPolicy Bypass -File uninstall.ps1 [-Dir <安装目录>]
#>
param([string]$Dir = "$env:LOCALAPPDATA\aiw-bridge")
$ErrorActionPreference = 'Continue'
Unregister-ScheduledTask -TaskName 'aiw-bridge' -Confirm:$false -ErrorAction SilentlyContinue
# 只停可执行文件在本目录里的进程（uv、Python、frpc、cloudflared）。
# 不按命令行匹配：运行本脚本的 PowerShell 命令行里也有这个目录，会把自己杀掉（实测踩过）。
Get-CimInstance Win32_Process | Where-Object {
  $_.ProcessId -ne $PID -and $_.ExecutablePath -and $_.ExecutablePath.StartsWith($Dir + '\', 'OrdinalIgnoreCase')
} | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep 2
Remove-Item -Recurse -Force $Dir -ErrorAction SilentlyContinue
if (Test-Path $Dir) { Write-Host "还有文件没删掉：$Dir（可能被占用，重启后再删）" } else { Write-Host '已卸载' }
