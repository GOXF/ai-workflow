# 建低权限本地账户 ci-runner，给 CI runner 用（2026-12-29 Hark sched2，用户 15:25 北京批第 3 条 / runner-plan.md §6）。
# 只加针对 ci-runner 的权限项，不改别人的：自己的工作目录可写；业务目录只读（拒绝写/删）；密钥目录拒绝读写；盘根拒绝新建。
# 密码随机生成，只存 C:\ProgramData\goxf-ci\ci-runner.pw（仅 SYSTEM/Administrators 可读），不打印。
# 回滚：见同目录 README（icacls <目录> /remove:g ci-runner /remove:d ci-runner；Remove-LocalUser ci-runner）。
param([string[]]$Own, [string[]]$ReadOnly = @(), [string[]]$DenyRead = @(), [string]$Log = 'C:\ProgramData\goxf-ci\acl.log', [switch]$NoRoot)
$ErrorActionPreference = 'Continue'
$K = 'C:\ProgramData\goxf-ci'; New-Item -ItemType Directory -Force $K | Out-Null
icacls $K /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' | Out-Null
$U = 'ci-runner'
if (-not (Get-LocalUser $U -ErrorAction SilentlyContinue)) {
  $chars = [char[]]'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789!#%+=_-'
  $rng = [Security.Cryptography.RandomNumberGenerator]::Create(); $b = New-Object byte[] 28; $rng.GetBytes($b)
  $pw = -join ($b | % { $chars[$_ % $chars.Length] }); $pw = $pw + 'a9!'
  [IO.File]::WriteAllText("$K\ci-runner.pw", $pw)
  New-LocalUser $U -Password (ConvertTo-SecureString $pw -AsPlainText -Force) -PasswordNeverExpires -UserMayNotChangePassword -Description 'GOXF CI runner (low privilege, 2026-12-29 Hark)' | Out-Null
  Add-LocalGroupMember -SID 'S-1-5-32-545' -Member $U -ErrorAction SilentlyContinue
  "created $U"
} else { "exists $U" }
Add-Type -TypeDefinition @'
using System; using System.Runtime.InteropServices; using System.Security.Principal;
public static class Lsa {
  [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)] struct US { public ushort L; public ushort M; public string B; }
  [StructLayout(LayoutKind.Sequential)] struct OA { public int L; public IntPtr R; public IntPtr N; public uint A; public IntPtr S; public IntPtr Q; }
  [DllImport("advapi32", CharSet=CharSet.Unicode)] static extern uint LsaOpenPolicy(IntPtr s, ref OA o, uint a, out IntPtr h);
  [DllImport("advapi32", CharSet=CharSet.Unicode)] static extern uint LsaAddAccountRights(IntPtr h, byte[] sid, US[] r, uint n);
  [DllImport("advapi32")] static extern uint LsaClose(IntPtr h);
  public static uint Add(string account, string right) {
    var sid = (SecurityIdentifier)new NTAccount(account).Translate(typeof(SecurityIdentifier));
    byte[] b = new byte[sid.BinaryLength]; sid.GetBinaryForm(b, 0);
    OA o = new OA(); IntPtr h; uint r = LsaOpenPolicy(IntPtr.Zero, ref o, 0x00000800 | 0x00000010, out h); if (r != 0) return r;
    US[] u = new US[1]; u[0].B = right; u[0].L = (ushort)(right.Length * 2); u[0].M = (ushort)(right.Length * 2 + 2);
    r = LsaAddAccountRights(h, b, u, 1); LsaClose(h); return r;
  }
}
'@
foreach ($r in 'SeServiceLogonRight', 'SeBatchLogonRight', 'SeDenyInteractiveLogonRight', 'SeDenyRemoteInteractiveLogonRight') { "$r -> " + [Lsa]::Add("$env:COMPUTERNAME\$U", $r) }
# 权限项（目录大时传播要几分钟，放到后台跑，结果写 $Log）
$own = $Own | ? { Test-Path $_ }
$sys = @('Windows', 'Program Files', 'Program Files (x86)', 'ProgramData', 'Users', '$RECYCLE.BIN', 'System Volume Information', 'Recovery', 'PerfLogs')
$tops = @(Get-PSDrive -PSProvider FileSystem | ? { $_.Used -ne $null -and $_.Root -match '^[A-Z]:\\$' } | % { $_.Root })
$denyW = @(); foreach ($t in $tops) { Get-ChildItem $t -Force -Directory -ErrorAction SilentlyContinue | ? { $sys -notcontains $_.Name -and $_.Name -notlike '$*' -and $_.Name -ne 'Config.Msi' -and -not ($_.Attributes -band [IO.FileAttributes]::ReparsePoint) } | % { $denyW += $_.FullName } }
$denyW = @($denyW | ? { $p = $_.TrimEnd('\'); -not ($own | ? { $_.TrimEnd('\') -eq $p }) -and -not ($DenyRead | ? { $_.TrimEnd('\') -eq $p }) })
$plan = @{ own = $own; deny_write = $denyW; deny_read = @($DenyRead | ? { Test-Path $_ }) + $K; roots = $tops }
$plan | ConvertTo-Json -Depth 3 | Set-Content "$K\acl-plan.json" -Encoding UTF8
$job = {
  param($planFile, $U, $Log, $NoRoot)
  # 本进程进入后台模式（降 CPU/IO/内存优先级）；权限传播在本进程内做（.NET SetAccessControl），所以全程低优先级，不和业务抢盘
  Add-Type -Name P -Namespace W -MemberDefinition '[DllImport("kernel32")] public static extern bool SetPriorityClass(IntPtr h, uint c); [DllImport("kernel32")] public static extern IntPtr GetCurrentProcess();'
  [void][W.P]::SetPriorityClass([W.P]::GetCurrentProcess(), 0x00100000)
  $p = Get-Content $planFile -Raw -Encoding UTF8 | ConvertFrom-Json
  function L($m) { Add-Content $Log ("{0:HH:mm:ss} {1}" -f (Get-Date), $m) -Encoding UTF8 }
  $inh = [Security.AccessControl.InheritanceFlags]'ContainerInherit,ObjectInherit'; $pr = [Security.AccessControl.PropagationFlags]::None
  function Rule($d, $rights, $type, $inherit) {
    try { $di = [IO.DirectoryInfo]$d; $sec = $di.GetAccessControl('Access')
      $r = New-Object Security.AccessControl.FileSystemAccessRule($U, [Security.AccessControl.FileSystemRights]$rights, $(if ($inherit) { $inh } else { 'None' }), $pr, $type)
      $sec.AddAccessRule($r); $di.SetAccessControl($sec); L "$type $rights $d ok" } catch { L "$type $rights $d 失败 $($_.Exception.Message)" } }
  if (-not $NoRoot) { foreach ($r in $p.roots) { Rule $r 'CreateFiles,CreateDirectories' 'Deny' $false } }
  foreach ($d in $p.deny_read) { Rule $d 'Read,Write,Delete,DeleteSubdirectoriesAndFiles' 'Deny' $true }
  foreach ($d in $p.deny_write) { Rule $d 'Write,Delete,DeleteSubdirectoriesAndFiles' 'Deny' $true }
  foreach ($d in $p.own) { Rule $d 'Modify' 'Allow' $true }
  L 'DONE'
}
# MCP 通道会在命令结束时收掉子进程，所以权限项交给一次性 SYSTEM 计划任务在后台跑（低优先级）
Set-Content "$K\acl-job.ps1" ("`$job = {" + $job.ToString() + "}`r`n& `$job '$K\acl-plan.json' '$U' '$Log' `$$([bool]$NoRoot)") -Encoding UTF8
$a = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -File $K\acl-job.ps1"
$st = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Hours 3) -Priority 9 -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'goxf-ci-acl' -Action $a -Settings $st -User 'SYSTEM' -RunLevel Highest -Force | Out-Null
Start-ScheduledTask -TaskName 'goxf-ci-acl'
"acl job started; plan: own=$($own.Count) deny_write=$($denyW.Count) deny_read=$($plan.deny_read.Count)"
$plan.own; '-- deny_write:'; $denyW; '-- deny_read:'; $plan.deny_read
