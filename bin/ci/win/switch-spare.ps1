# 生产机常驻编译机服务切到低权限账户 ci-runner（2026-12-29 Hark sched2，用户 15:25 北京批第 3 条）。
# 一次性 SYSTEM 计划任务 goxf-ci-switch-spare 跑：先等权限项做完（acl.log 出现 DONE），再等编译机空闲（没有 Runner.Worker），
# 立刻停服务 → 改登录账户 → 启动；60 秒内没起来或不是 ci-runner 在跑，就自动改回 NETWORK SERVICE。只重启这个服务，不重启整机。
$ErrorActionPreference = 'Continue'
$svc = 'actions.runner.GOXF-douyin-console.douyin-prod-spare'; $root = 'D:\douyin-ci-spare'; $K = 'C:\ProgramData\goxf-ci'
function L($m) { Add-Content "$K\switch-spare.log" ("{0:yyyy-MM-dd HH:mm:ss} {1}" -f (Get-Date), $m) -Encoding UTF8 }
function Busy { @(Get-CimInstance Win32_Process -Filter "Name='Runner.Worker.exe'" | ? { $_.ExecutablePath -like "$root\*" }).Count -gt 0 }
$t0 = Get-Date
while (-not (Select-String -Path "$K\acl.log" -Pattern 'DONE' -Quiet -ErrorAction SilentlyContinue)) {
  if (((Get-Date) - $t0).TotalHours -gt 3) { L '等权限项超过 3 小时，放弃'; exit 1 }; Start-Sleep 20 }
L '权限项已完成，等编译机空闲'
while ($true) {
  if (((Get-Date) - $t0).TotalHours -gt 10) { L '10 小时内没等到空闲，放弃（下次再跑本任务）'; exit 1 }
  if (-not (Busy)) { Start-Sleep 1; if (-not (Busy)) { break } }
  Start-Sleep 2
}
L '空闲，停服务切账户'
Stop-Service $svc -Force; (Get-Service $svc).WaitForStatus('Stopped', '00:01:00')
$pw = (Get-Content "$K\ci-runner.pw" -Raw).Trim()
$r = & sc.exe config $svc obj= ".\ci-runner" password= $pw; $pw = $null; L "sc config: $($r -join ' ')"
Start-Service $svc -ErrorAction SilentlyContinue; Start-Sleep 60
$lis = Get-CimInstance Win32_Process -Filter "Name='Runner.Listener.exe'" | ? { $_.ExecutablePath -like "$root\*" } | select -First 1
$owner = if ($lis) { (Invoke-CimMethod -InputObject $lis -MethodName GetOwner).User } else { '' }
$diag = Get-ChildItem "$root\runner\_diag\Runner_*.log" -ErrorAction SilentlyContinue | sort LastWriteTime | select -Last 1
$listening = $diag -and (Select-String -Path $diag.FullName -Pattern 'Listening for Jobs' -SimpleMatch -Quiet)
if ((Get-Service $svc).Status -eq 'Running' -and $owner -eq 'ci-runner' -and $listening) { L "切换成功：服务以 ci-runner 运行，编译机在线（$($diag.Name)）"; exit 0 }
L "切换失败（状态 $((Get-Service $svc).Status)，进程属主 '$owner'，listening=$listening），改回 NETWORK SERVICE"
Stop-Service $svc -Force -ErrorAction SilentlyContinue
& sc.exe config $svc obj= "NT AUTHORITY\NetworkService" password= "" | Out-Null
Start-Service $svc; Start-Sleep 20; L "已改回：$((Get-Service $svc).Status)"
exit 2
