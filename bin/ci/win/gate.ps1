# GOXF CI 本机准入门槛 + 看门狗 + Job Object（Windows：生产机、开发机）。2026-12-29 Hark sched2。
# 依据：用户 2026-12-29 15:26 / 15:31 / 15:33 北京（宿主机永远不卡死；自适应保留量；降速→停接→暂停→杀；看门狗；开发机让路），
#       work/ci/limits-research.md §1.2 §2.4。阈值在 D:\ci-gate\gate.json，说明见 sched-contract.md §6。
# 以 SYSTEM 计划任务 goxf-ci-gate 开机自启（生产机每天 06:00 开机后自动起来），每 5 秒把 CI 进程收进 Job Object「goxf-ci」，
# 每 15 秒采样、判档、调 Job 的 CPU 硬上限/内存上限，写 D:\ci-gate\state.json（LLY 桥探测读它，调度器只按它派单）。
# CI 进程 = 配置 roots 下的 Runner.Worker 及其全部子进程。业务进程不动（保持正常优先级）。
# 2026-12-29 18:10 北京 sched3 修回归（sched-contract §6.9）：runner 本体（RunnerService/Runner.Listener）不再收进 Job——
#   之前 Listener 在 Job 里，新 Worker 继承 5–30% CPU 硬上限，30 秒启动交接超时，job 全部无日志失败。
# 2026-12-29 18:40 北京 sched4：Job 内存上限 = max(ci_mem_min_gb, 原公式)，生产机 gate.json 设 4（CI 保底 4G），保护链不变。
#   另（sched3）：任一 Worker 起来后 worker_grace_s（默认 60）秒内 CPU 上限不降（且不低于 grace_cap_pct，默认 50%），这段时间不暂停；内存上限至少留 1.5G 余量。
$ErrorActionPreference = 'Continue'
$Dir = 'D:\ci-gate'
$C = Get-Content "$Dir\gate.json" -Raw | ConvertFrom-Json
Add-Type -TypeDefinition @'
using System; using System.Runtime.InteropServices;
public static class GJ {
  [StructLayout(LayoutKind.Sequential)] struct BASIC { public long a; public long b; public uint LimitFlags; public UIntPtr minws; public UIntPtr maxws; public uint apl; public UIntPtr aff; public uint PriorityClass; public uint sched; }
  [StructLayout(LayoutKind.Sequential)] struct IOC { public ulong a, b, c, d, e, f; }
  [StructLayout(LayoutKind.Sequential)] struct EXT { public BASIC Basic; public IOC Io; public UIntPtr ProcMem; public UIntPtr JobMem; public UIntPtr PeakProc; public UIntPtr PeakJob; }
  [StructLayout(LayoutKind.Sequential)] struct RATE { public uint Flags; public uint Rate; }
  [StructLayout(LayoutKind.Sequential)] struct ACC { public long User; public long Kernel; public long pu; public long pk; public uint pf; public uint TotalProcesses; public uint ActiveProcesses; public uint term; }
  [DllImport("kernel32", CharSet=CharSet.Unicode, SetLastError=true)] static extern IntPtr CreateJobObject(IntPtr a, string n);
  [DllImport("kernel32", SetLastError=true)] static extern bool SetInformationJobObject(IntPtr j, int c, ref EXT i, int l);
  [DllImport("kernel32", SetLastError=true)] static extern bool SetInformationJobObject(IntPtr j, int c, ref RATE i, int l);
  [DllImport("kernel32", SetLastError=true)] static extern bool QueryInformationJobObject(IntPtr j, int c, out ACC i, int l, IntPtr r);
  [DllImport("kernel32", SetLastError=true)] static extern bool AssignProcessToJobObject(IntPtr j, IntPtr p);
  [DllImport("kernel32", SetLastError=true)] static extern bool IsProcessInJob(IntPtr p, IntPtr j, out bool r);
  [DllImport("kernel32", SetLastError=true)] static extern bool TerminateJobObject(IntPtr j, uint c);
  [DllImport("kernel32", SetLastError=true)] static extern IntPtr OpenProcess(uint a, bool i, int pid);
  [DllImport("kernel32")] static extern bool CloseHandle(IntPtr h);
  [DllImport("ntdll")] static extern int NtSuspendProcess(IntPtr p);
  [DllImport("ntdll")] static extern int NtResumeProcess(IntPtr p);
  public static IntPtr Job;
  public static void Open(string name) { Job = CreateJobObject(IntPtr.Zero, name); }
  public static bool Limit(long memBytes, uint pctTimes100) {
    EXT e = new EXT(); e.Basic.LimitFlags = 0x200 | 0x20; e.Basic.PriorityClass = 0x4000; e.JobMem = (UIntPtr)(ulong)memBytes;
    bool ok = SetInformationJobObject(Job, 9, ref e, Marshal.SizeOf(typeof(EXT)));
    RATE r = new RATE(); r.Flags = 0x1 | 0x4; r.Rate = Math.Max(100u, Math.Min(10000u, pctTimes100));
    return SetInformationJobObject(Job, 15, ref r, Marshal.SizeOf(typeof(RATE))) && ok;
  }
  public static long CpuTime() { ACC a; return QueryInformationJobObject(Job, 1, out a, Marshal.SizeOf(typeof(ACC)), IntPtr.Zero) ? a.User + a.Kernel : 0; }
  public static int Active() { ACC a; return QueryInformationJobObject(Job, 1, out a, Marshal.SizeOf(typeof(ACC)), IntPtr.Zero) ? (int)a.ActiveProcesses : 0; }
  public static int Assign(int pid) {
    IntPtr p = OpenProcess(0x0100 | 0x0001 | 0x1000 | 0x0800, false, pid); if (p == IntPtr.Zero) return -1;
    try { bool inj; IsProcessInJob(p, Job, out inj); if (inj) return 0; return AssignProcessToJobObject(Job, p) ? 1 : -2; } finally { CloseHandle(p); }
  }
  public static bool InJob(int pid) { IntPtr p = OpenProcess(0x1000, false, pid); if (p == IntPtr.Zero) return false; bool r; IsProcessInJob(p, Job, out r); CloseHandle(p); return r; }
  public static void Suspend(int pid, bool on) { IntPtr p = OpenProcess(0x0800, false, pid); if (p == IntPtr.Zero) return; if (on) NtSuspendProcess(p); else NtResumeProcess(p); CloseHandle(p); }
  public static bool Kill() { return TerminateJobObject(Job, 1); }
}
'@
[GJ]::Open('Global\goxf-ci')
$LP = (Get-CimInstance Win32_ComputerSystem).NumberOfLogicalProcessors
$TotGB = (Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB
function J($o, $k, $d) { if ($null -ne $o.$k) { $o.$k } else { $d } }
$hist = "$Dir\hist.csv"; $state = 'HOLD'; $reason = '启动'; $clean = 0; $blockSince = $null; $frozenSince = $null; $frozen = $false
$prevCpu = [GJ]::CpuTime(); $prevT = Get-Date; $lastHist = [datetime]::MinValue; $resAt = [datetime]::MinValue; $res = $null
$base = @{}; $slow = @{}; $ciPids = @()
function Log($m) { Add-Content "$Dir\gate.log" ("{0:yyyy-MM-dd HH:mm:ss} {1}" -f (Get-Date), $m) }
function InRoots($p) { if (-not $p) { return $false }; foreach ($r in $C.roots) { if ($p -like "$r*") { return $true } }; return $false }
function Tree {
  # 返回 CI 进程（Runner.Worker 及其子孙；不含 RunnerService/Runner.Listener）的 pid 列表；顺带记最新 Worker 的启动时间
  $all = Get-CimInstance Win32_Process -Property ProcessId, ParentProcessId, Name, ExecutablePath, CreationDate
  $ws = @($all | ? { $_.Name -eq 'Runner.Worker.exe' -and (InRoots $_.ExecutablePath) })
  $script:workerAt = if ($ws) { ($ws | sort CreationDate | select -Last 1).CreationDate } else { $null }
  $roots = @($ws | % { [int]$_.ProcessId })
  $kids = @{}; foreach ($x in $all) { $k = [int]$x.ParentProcessId; if (-not $kids[$k]) { $kids[$k] = @() }; $kids[$k] += [int]$x.ProcessId }
  $out = @(); $q = New-Object System.Collections.Queue; $roots | % { $q.Enqueue($_) }
  while ($q.Count) { $p = $q.Dequeue(); if ($out -contains $p) { continue }; $out += $p; if ($kids[$p]) { $kids[$p] | % { $q.Enqueue($_) } } }
  return $out
}
function Probe($h) {
  $sw = [Diagnostics.Stopwatch]::StartNew()
  try { $t = New-Object Net.Sockets.TcpClient; $a = $t.BeginConnect($h.host, [int]$h.port, $null, $null)
        if (-not $a.AsyncWaitHandle.WaitOne(10000)) { $t.Close(); return 10.0 }; $t.EndConnect($a); $t.Close() } catch { return 10.0 }
  return [math]::Round($sw.Elapsed.TotalSeconds, 3)
}
function Reserve {
  # 保留量 = max(10%, 业务近 7 天 P95 + 5%)；历史不足 24 小时按 25%
  $rows = @(); if (Test-Path $hist) { $cut = (Get-Date).AddDays(-7); $rows = @(Import-Csv $hist | ? { [datetime]$_.t -ge $cut }) }
  $span = if ($rows.Count -gt 1) { ([datetime]$rows[-1].t - [datetime]$rows[0].t).TotalHours } else { 0 }
  if ($span -lt (J $C 'hist_min_h' 24)) { return @{ cpu = 25.0; mem = 0.25 * $TotGB; nohist = $true; src = ("无足够历史（{0:N1} 小时），整机留 25% 余量" -f $span) } }
  $pc = ($rows | % { [double]$_.bc } | sort)[[int][math]::Floor(0.95 * ($rows.Count - 1))]
  $pm = ($rows | % { [double]$_.bm } | sort)[[int][math]::Floor(0.95 * ($rows.Count - 1))]
  if ($rows.Count -gt 12000) { $rows | select -Last 10080 | Export-Csv $hist -NoTypeInformation }
  return @{ cpu = [math]::Max(10, $pc + 5); mem = [math]::Max(0.1 * $TotGB, $pm + 0.05 * $TotGB); nohist = $false; src = ("近 7 天业务 P95：CPU {0:N0}%、内存 {1:N1}G（+5%）" -f $pc, $pm) }
}
$tick = 0; $freezes = @()
foreach ($p in (Tree)) { [GJ]::Suspend($p, $false) }   # 启动时先恢复（上一个 gate 进程可能停在暂停状态）
# 旧版会暂停 Listener：启动时也恢复 roots 下的 runner 本体；Listener 若还在 Job 里（旧版收进去的，Job 里的进程移不出来），记一笔，等常驻编译机空闲重启服务
$workerAt = $null; $graceCap = 0; $lastCap = 5; $lastMem = [long]([math]::Max(0.5, [double](J $C 'ci_mem_min_gb' 0)) * 1GB)
Get-CimInstance Win32_Process | ? { $_.Name -match '^(Runner\.Listener|RunnerService)\.exe$' -and (InRoots $_.ExecutablePath) } | % { [GJ]::Suspend([int]$_.ProcessId, $false); if ([GJ]::InJob([int]$_.ProcessId)) { Log "提示：$($_.Name) $($_.ProcessId) 仍在 Job 里（旧版收的），需空闲时重启该 runner 服务才移出" } }
while ($true) {
  try {
    $ciPids = Tree
    # 新 Worker 一出现（5 秒内）先把上限抬起来再收进 Job，不等 15 秒一次的采样
    if ($workerAt -and ((Get-Date) - $workerAt).TotalSeconds -lt (J $C 'worker_grace_s' 60) -and -not $graceCap) {
      $graceCap = [math]::Max($lastCap, (J $C 'grace_cap_pct' 50)); if ($frozen) { $ciPids | % { [GJ]::Suspend($_, $false) }; $frozen = $false }
      [void][GJ]::Limit([long]($lastMem + 1.5GB), [uint32]($graceCap * 100)); Log "Worker 启动宽限：CPU 上限 $graceCap%（$((J $C 'worker_grace_s' 60)) 秒内不降）" }
    foreach ($p in $ciPids) { if ([GJ]::Assign($p) -eq 1) { Log "收进 Job：$p" } }
    if ($frozen -and -not $graceCap) { $ciPids | % { [GJ]::Suspend($_, $true) } }   # 暂停期间新生的子进程也停住
    if (($tick++ % 3) -ne 0) { Start-Sleep 5; continue }
    # ---- 采样（CIM 性能类，与系统语言无关）----
    $cpu = (Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor -Filter "Name='_Total'").PercentProcessorTime
    $sys = Get-CimInstance Win32_PerfFormattedData_PerfOS_System; $mem = Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory
    $availGB = $mem.AvailableMBytes / 1024; $pagesIn = $mem.PagesInputPersec; $qlen = $sys.ProcessorQueueLength / $LP
    $now = Get-Date; $ct = [GJ]::CpuTime(); $dt = ($now - $prevT).TotalSeconds
    $ciPct = if ($dt -gt 0) { [math]::Min(100, ($ct - $prevCpu) / 1e7 / $dt / $LP * 100) } else { 0 }; $prevCpu = $ct; $prevT = $now
    $bizPct = [math]::Max(0, $cpu - $ciPct)
    $ciGB = 0; foreach ($p in $ciPids) { $pp = Get-Process -Id $p -ErrorAction SilentlyContinue; if ($pp) { $ciGB += $pp.PrivateMemorySize64 / 1GB } }
    $bizGB = [math]::Max(0, $TotGB - $availGB - $ciGB)
    $running = @(Get-CimInstance Win32_Process -Filter "Name='Runner.Worker.exe'" | ? { InRoots $_.ExecutablePath }).Count
    $disks = @($C.disks | % { $d = Get-PSDrive ($_.Substring(0, 1)) -ErrorAction SilentlyContinue; if ($d) { @{ n = $_; free = $d.Free / 1GB; size = ($d.Free + $d.Used) / 1GB } } })
    $idle = 999999
    if ((J $C 'idle_required_s' 0) -gt 0) { $f = "$Dir\user\idle.txt"; $idle = 0
      if ((Test-Path $f) -and ((Get-Date) - (Get-Item $f).LastWriteTime).TotalSeconds -lt 60) { $idle = [int](Get-Content $f -Raw) } }
    $health = @{}; foreach ($h in $C.health) { $health[$h.name] = Probe $h }
    if (-not $res -or ($now - $resAt).TotalHours -ge 1) { $res = Reserve; $resAt = $now }
    if (($now - $lastHist).TotalSeconds -ge 60) { [pscustomobject]@{ t = $now.ToString('s'); bc = [math]::Round($bizPct, 1); bm = [math]::Round($bizGB, 2) } | Export-Csv $hist -Append -NoTypeInformation; $lastHist = $now }
    # ---- 看门狗 ----
    $wd = @(); foreach ($k in $health.Keys) { $v = $health[$k]; $b = $base[$k]
      $lim = if ($b) { [math]::Max((J $C 'health_slow_s' 2), 5 * $b) } else { 2 * (J $C 'health_slow_s' 2) }
      if ($v -gt $lim) { $slow[$k] = 1 + (J $slow $k 0); if ($slow[$k] -ge 2) { $wd += "$k $v s" } } else { $slow[$k] = 0; $base[$k] = if ($b) { 0.8 * $b + 0.2 * $v } else { $v } } }
    # ---- 判档 ----
    $H = $C.hold; $B = $C.block; $floor = J $C 'mem_floor_gb' 1.5
    $headCpu = if ($res.nohist) { $res.cpu } else { [math]::Max(10, $res.cpu - $bizPct) }
    $headMem = if ($res.nohist) { [math]::Max($floor, $res.mem) } else { [math]::Max([math]::Max($floor, 0.1 * $TotGB), $res.mem - $bizGB) }
    $blk = @(); $hold = @()
    if ($qlen -gt $B.queue) { $blk += ("CPU 排队 {0:N1}/核" -f $qlen) }
    $memTight = $availGB -lt $headMem   # 换页只在内存也紧时才算压力（Pages Input 含读文件映射，内存充足时很高也不代表业务在等内存）
    if ($pagesIn -gt $B.pages_in -and $memTight) { $blk += "换页 $pagesIn/s 且内存紧" }
    if ($availGB -lt [math]::Max($floor, 0.1 * $TotGB)) { $blk += ("可用内存 {0:N1}G 低于下限" -f $availGB) }
    $low = @($disks | ? { $_.free -lt [math]::Max(0.1 * $_.size, (J $C 'disk_floor_gb' 10)) } | % { $_.n }); if ($low) { $blk += "磁盘余量低 $($low -join ',')" }
    if ($wd) { $blk += "看门狗：响应变慢 $($wd -join ',')" }
    if ($idle -lt (J $C 'idle_block_s' 120)) { $blk += "用户在用（空闲 $idle 秒）" }
    if ($qlen -gt $H.queue) { $hold += ("CPU 排队 {0:N1}/核" -f $qlen) }
    if ($pagesIn -gt $H.pages_in -and $memTight) { $hold += "换页 $pagesIn/s 且内存紧" }
    if ($bizPct -gt 100 - $headCpu) { $hold += ("业务 CPU {0:N0}% 超预算" -f $bizPct) }
    if ($idle -lt (J $C 'idle_required_s' 0)) { $hold += "用户空闲 $idle 秒 < 要求" }
    $calm = ($qlen -lt $H.queue / 2) -and (-not $memTight -or $pagesIn -lt $H.pages_in / 2) -and -not $hold -and -not $blk
    if ($blk) { $state = 'BLOCK'; $reason = $blk -join '；'; $clean = 0 }
    elseif ($hold) { $state = 'HOLD'; $reason = $hold -join '；'; $clean = 0 }
    else { if ($calm) { $clean++ } else { $clean = 0 }; if ($state -eq 'OK' -or $clean -ge 2) { $state = 'OK'; $reason = '正常' } else { $state = 'HOLD'; $reason = '回差：等连续 2 次平稳' } }
    # 名额 = min(CPU、内存、磁盘预算 / 画像, 静态上限 − 在跑)
    $Cb = (100 - $bizPct - $ciPct - $headCpu) / 100 * $LP; $Mb = $availGB - $headMem
    $Db = (@($disks | % { $_.free - [math]::Max(0.1 * $_.size, (J $C 'disk_floor_gb' 10)) }) + 999 | measure -Minimum).Minimum
    $pf = $C.profiles.heavy
    $free = [int][math]::Max(0, [math]::Min([math]::Min([math]::Floor($Cb / $pf.c), [math]::Floor($Mb / $pf.m)), [math]::Min([math]::Floor($Db / $pf.d), $C.static_max - $running)))
    $pl = $C.profiles.light; $freeL = 0
    if ($pl) { $freeL = [int][math]::Max(0, [math]::Min([math]::Min([math]::Floor($Cb / $pl.c), [math]::Floor($Mb / $pl.m)), [math]::Min([math]::Floor($Db / $pl.d), $C.static_max - $running))) }
    if ($state -ne 'OK') { $free = 0; $freeL = 0 }
    # ---- 动作：降速 → 停接 → 暂停 → 杀 ----
    $acts = @()
    $cap = [math]::Max(5, [math]::Min(90, 100 - $headCpu - $bizPct))
    if ($state -eq 'HOLD') { $cap = [math]::Max(5, $cap / 2) }
    if ($state -eq 'BLOCK') { $cap = 5; if (-not $blockSince) { $blockSince = $now } } else { $blockSince = $null }
    if ($idle -lt (J $C 'idle_block_s' 120)) { $cap = [math]::Min($cap, 10) }
    $grace = $workerAt -and (($now - $workerAt).TotalSeconds -lt (J $C 'worker_grace_s' 60))
    if ($grace) { if (-not $graceCap) { $graceCap = [math]::Max($cap, (J $C 'grace_cap_pct' 50)) }; $cap = [math]::Max($cap, $graceCap); $acts += 'Worker 启动宽限' } else { $graceCap = 0 }
    # sched4（用户 2026-12-29 18:27 北京）：CI 内存保底 ci_mem_min_gb（gate.json，生产机 4G；未配=0 即旧行为）。上限 = max(保底, 原公式)；
    # 业务内存压力仍由上面判档 + 下面「降速→停接→暂停→杀」处理，保底不挡这条链（可用内存跌破下限/地板一半照样暂停/杀）。
    $memLim = [long](([math]::Max([double](J $C 'ci_mem_min_gb' 0), [math]::Max($ciGB + $(if ($grace) { 1.5 } else { 0.5 }), $ciGB + $availGB - $headMem))) * 1GB)
    [void][GJ]::Limit($memLim, [uint32]($cap * 100)); $lastCap = $cap; $lastMem = $memLim
    $severe = $wd -or ($availGB -lt $floor) -or ($blockSince -and ($now - $blockSince).TotalSeconds -ge (J $C 'freeze_after' 60))
    if ($state -eq 'BLOCK' -and $severe -and $running -gt 0 -and -not $frozen -and -not $grace) { $ciPids | % { [GJ]::Suspend($_, $true) }; $frozen = $true; $frozenSince = $now; $acts += '暂停 CI'
      $freezes = @($freezes | ? { ($now - $_).TotalSeconds -lt 600 }) + $now
      if ($freezes.Count -ge 3) { [void][GJ]::Kill(); $frozen = $false; $freezes = @(); $acts += '10 分钟内第 3 次暂停，杀 CI' } }
    # 只在回到 OK 才解冻，免得「解冻→压力→暂停」来回
    if ($frozen -and $state -eq 'OK') { $ciPids | % { [GJ]::Suspend($_, $false) }; $frozen = $false; $frozenSince = $null; $acts += '恢复 CI' }
    if ($frozen -and ((($state -eq 'BLOCK') -and ($now - $frozenSince).TotalSeconds -ge (J $C 'kill_after' 120)) -or $availGB -lt $floor / 2)) { [void][GJ]::Kill(); $frozen = $false; $acts += '杀 CI' }
    $code = @{ OK = 0; HOLD = 1; BLOCK = 2 }[$state]
    $o = [ordered]@{ at = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds(); name = $C.name; state = $state; code = $code; reason = $reason; free = $free; free_light = $freeL; running = $running
      frozen = $frozen; cap_pct = [math]::Round($cap, 1); mem_limit_gb = [math]::Round($memLim / 1GB, 2); actions = $acts
      budget = @{ cpu_cores = [math]::Round($Cb, 2); mem_gb = [math]::Round($Mb, 2); disk_gb = [math]::Round($Db, 1); head_cpu_pct = [math]::Round($headCpu, 1); head_mem_gb = [math]::Round($headMem, 2) }
      reserve = $res.src; m = @{ cpu = $cpu; biz_cpu = [math]::Round($bizPct, 1); ci_cpu = [math]::Round($ciPct, 1); avail_gb = [math]::Round($availGB, 2); queue_per_core = [math]::Round($qlen, 2); pages_in = $pagesIn; idle_s = $idle; health = $health; ci_procs = $ciPids.Count; ci_gb = [math]::Round($ciGB, 2) } }
    $j = $o | ConvertTo-Json -Depth 4 -Compress
    [IO.File]::WriteAllText("$Dir\state.tmp", $j); Move-Item "$Dir\state.tmp" "$Dir\state.json" -Force
    $key = "$state|$frozen|$($acts -join ',')"; if ($key -ne $lastKey) { Log "$state $reason 名额 $free 上限 $cap% $($acts -join ',')"; $lastKey = $key }
  } catch { Log "出错 $($_.Exception.Message)" }
  Start-Sleep 5
}
