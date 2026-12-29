# GOXF CI 开发机「用户空闲秒数」小助手（2026-12-29 Hark sched2，用户 15:31 北京 F）：在用户登录会话里跑（会话 0 的服务读不到用户输入），
# 每 15 秒把 GetLastInputInfo 算出的空闲秒数写 D:\ci-gate\user\idle.txt，gate.ps1 读它：空闲 ≥10 分钟才接新 job，<2 分钟在跑的压到 10%。
Add-Type -TypeDefinition @'
using System; using System.Runtime.InteropServices;
public static class Idle { [StructLayout(LayoutKind.Sequential)] struct LII { public uint cb; public uint t; }
  [DllImport("user32")] static extern bool GetLastInputInfo(ref LII l);
  public static uint Seconds() { LII l = new LII(); l.cb = 8; GetLastInputInfo(ref l); return ((uint)Environment.TickCount - l.t) / 1000; } }
'@
while ($true) { try { [IO.File]::WriteAllText('D:\ci-gate\user\idle.txt', [string][Idle]::Seconds()) } catch {}; Start-Sleep 15 }
