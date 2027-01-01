' GOXF CI idle helper launcher (2026-12-29 Hark sched2), hidden window
CreateObject("WScript.Shell").Run "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File D:\ci-gate\idle.ps1", 0, False
