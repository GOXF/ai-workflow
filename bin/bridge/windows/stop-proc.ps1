<#
安全停进程（2026-12-07 加，规则见 onboarding【Hark】「停进程」）。
只按程序完整路径（Get-Process 的 Path）匹配，不看命令行；排除自身 $PID 和它的上级进程链（父进程、祖父进程……），
免得把运行这个脚本的 PowerShell 或它的宿主一起停掉；先列出要停的进程，再逐个停；支持 -WhatIf / -Confirm。

用法（先点源加载函数，再调用）：
  . .\stop-proc.ps1
  Stop-ProcessByPath -Path 'C:\Tools\HarkBridge\bridge.exe' -WhatIf     # 只列出、不停
  Stop-ProcessByPath -Path 'C:\Tools\HarkBridge\bridge.exe'             # 列出后停
  Stop-ProcessByPath -Path 'C:\A\a.exe','C:\B\b.exe' -Confirm           # 多个路径，逐个确认
-Path 必须是完整路径（相对路径会按当前目录展开，只写名字会被拒绝）；比较不分大小写。
返回被停（或 -WhatIf 时将被停）的进程对象。拿不到 Path 的进程（权限不够、系统进程）一律不碰。
#>

function Get-AncestorPids {
    param([int]$StartPid = $PID)
    $seen = New-Object 'System.Collections.Generic.HashSet[int]'
    $cur = $StartPid
    while ($cur -gt 0 -and $seen.Add($cur)) {
        $parent = 0
        try {
            $p = Get-Process -Id $cur -ErrorAction Stop
            if ($p.PSObject.Properties['Parent'] -and $p.Parent) { $parent = [int]$p.Parent.Id }
        } catch { }
        if ($parent -eq 0 -and (Get-Command Get-CimInstance -ErrorAction SilentlyContinue)) {
            try {
                $c = Get-CimInstance Win32_Process -Filter "ProcessId=$cur" -ErrorAction Stop
                if ($c) { $parent = [int]$c.ParentProcessId }
            } catch { }
        }
        $cur = $parent
    }
    return , $seen
}

function Stop-ProcessByPath {
    [CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = 'Medium')]
    param(
        [Parameter(Mandatory = $true)][string[]]$Path
    )
    $targets = foreach ($p in $Path) {
        if ([string]::IsNullOrWhiteSpace($p) -or ($p -notmatch '[\\/]')) {
            throw "Path 要写程序完整路径，不能只写名字：'$p'"
        }
        [System.IO.Path]::GetFullPath($p)
    }
    $skip = Get-AncestorPids -StartPid $PID
    $hits = @(Get-Process -ErrorAction SilentlyContinue | Where-Object {
            $proc = $_
            $proc.Path -and -not $skip.Contains([int]$proc.Id) -and
            @($targets | Where-Object { $_ -ieq $proc.Path }).Count -gt 0
        })
    if ($hits.Count -eq 0) {
        Write-Host "没有按这些路径运行的进程（已排除自身 PID $PID 及上级进程）：$($targets -join '; ')"
        return
    }
    Write-Host "将停止以下 $($hits.Count) 个进程（已排除自身 PID $PID 及上级进程）："
    foreach ($h in $hits) { Write-Host ('{0,8}  {1,-24}  {2}' -f $h.Id, $h.ProcessName, $h.Path) }
    foreach ($h in $hits) {
        if ($PSCmdlet.ShouldProcess("PID $($h.Id) $($h.Path)", '停止进程')) {
            try { Stop-Process -Id $h.Id -Force -ErrorAction Stop }
            catch { Write-Warning "PID $($h.Id) 停止失败：$($_.Exception.Message)" }
        }
        $h
    }
}
