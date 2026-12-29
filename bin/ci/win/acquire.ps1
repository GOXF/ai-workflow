# GOXF CI 生产机编译锁 · 任务开始钩子（2026-12-29，用户 13:58 北京批 runner 方案 Q4：生产机同一时间只跑一个编译）
# 常驻编译机 douyin-prod-spare 和 LLY 桥发的一次性编译机（D:\aiw-ci）都在 .env 里挂这个钩子，共用 compile.lock。
# 锁里记持锁任务的 Runner.Worker 进程号 + 创建时间；那个进程没了（任务结束/掉线/06:00 关机重开）锁自动作废。
$ErrorActionPreference = 'Continue'
$lockf = Join-Path $PSScriptRoot 'compile.lock'
function Info($id) { Get-CimInstance Win32_Process -Filter "ProcessId=$id" -ErrorAction SilentlyContinue }
function WorkerPid { $p = $PID; for ($i = 0; $i -lt 12; $i++) { $w = Info $p; if (-not $w) { break }; if ($w.Name -eq 'Runner.Worker.exe') { return [int]$w.ProcessId }; $p = $w.ParentProcessId }; return [int]$PID }
$me = WorkerPid; $meT = (Info $me).CreationDate.Ticks
# 2026-12-29 sched2：本机 gate 为 BLOCK（业务在等资源/看门狗）时先等它缓过来再开跑，最多 30 分钟（常驻编译机也照此「停接」）
$gs = 'D:\ci-gate\state.json'; $t0 = Get-Date
while ((Test-Path $gs) -and ((Get-Date) - $t0).TotalMinutes -lt 30) {
  $g = $null; try { $g = Get-Content $gs -Raw -Encoding UTF8 | ConvertFrom-Json } catch { }
  if (-not $g -or ([DateTimeOffset]::UtcNow.ToUnixTimeSeconds() - [int64]$g.at) -gt 90 -or [int]$g.code -lt 2) { break }
  Write-Host "本机 gate BLOCK（$($g.reason)），等它缓过来"; Start-Sleep 15
}
$deadline = (Get-Date).AddMinutes(170)
while ($true) {
  try {
    $fs = [IO.File]::Open($lockf, 'CreateNew', 'Write', 'None')
    $w = New-Object IO.StreamWriter($fs); $w.Write("$me|$meT|$env:RUNNER_NAME|$env:GITHUB_REPOSITORY|$env:GITHUB_JOB"); $w.Close()
    Write-Host "编译锁已拿到（$env:RUNNER_NAME）"; exit 0
  } catch { }
  $c = @(((Get-Content $lockf -Raw -ErrorAction SilentlyContinue) + '') -split '\|')
  if ($c.Count -lt 2) { Start-Sleep 2; $c = @(((Get-Content $lockf -Raw -ErrorAction SilentlyContinue) + '') -split '\|') }
  $alive = $false
  if ($c.Count -ge 2 -and $c[0] -match '^\d+$') { $h = Info ([int]$c[0]); if ($h -and $h.CreationDate.Ticks -eq [long]$c[1]) { $alive = $true } }
  if (-not $alive) { Remove-Item $lockf -Force -ErrorAction SilentlyContinue; Write-Host "清掉失效的编译锁：$($c -join ' ')"; continue }
  if ([int]$c[0] -eq $me) { exit 0 }
  if ((Get-Date) -gt $deadline) { Write-Host "等编译锁超过 170 分钟，放弃"; exit 1 }
  Write-Host "等编译锁：$($c[2]) $($c[3]) $($c[4]) 正在跑"; Start-Sleep 15
}
