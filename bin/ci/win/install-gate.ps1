# 装 GOXF CI gate（2026-12-29 Hark sched2）。参数 -Idle 开发机才装用户空闲小助手。回滚见 C:\aiw-frp\archive\ci-sched2-20261229\README.md
param([switch]$Idle)
$D = 'D:\ci-gate'; New-Item -ItemType Directory -Force "$D\user" | Out-Null
icacls $D /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F" "*S-1-5-32-545:(OI)(CI)RX" | Out-Null
icacls "$D\user" /grant "*S-1-5-32-545:(OI)(CI)M" | Out-Null
$a = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File $D\gate.ps1"
$t = New-ScheduledTaskTrigger -AtStartup
$s = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -Priority 4
Register-ScheduledTask -TaskName 'goxf-ci-gate' -Action $a -Trigger $t -Settings $s -User 'SYSTEM' -RunLevel Highest -Force | Out-Null
if ($Idle) {
  $u = (Get-CimInstance Win32_ComputerSystem).UserName
  $a2 = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument "$D\idle.vbs"
  $t2 = New-ScheduledTaskTrigger -AtLogOn
  $p2 = New-ScheduledTaskPrincipal -GroupId "S-1-5-32-545" -RunLevel Limited
  $s2 = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
  Register-ScheduledTask -TaskName 'goxf-ci-idle' -Action $a2 -Trigger $t2 -Principal $p2 -Settings $s2 -Force | Out-Null
  Start-ScheduledTask -TaskName 'goxf-ci-idle'
}
Start-ScheduledTask -TaskName 'goxf-ci-gate'
Start-Sleep 25
Get-Content "$D\state.json" -Raw
