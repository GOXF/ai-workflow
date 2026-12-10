#!/usr/bin/env python3
"""查各机器空不空，给「谁空谁跑」挑机器（docs/machine-pick.md）。只读：只跑查看命令，不改任何机器。

用法：python3 bin/machines-idle.py [--os linux|windows] [--arch x86_64|aarch64]
        [--mem 4] [--disk 10] [--json] [--config 路径]
机器清单是服务器私密文件 /root/ops/machines.json（格式见 templates/machines.example.json），不进仓库。
"""
import argparse, json, os, subprocess, sys
from datetime import datetime, timedelta, timezone

CONFIG = os.environ.get("AIW_MACHINES", os.path.join(os.environ.get("AIW_OPS", "/root/ops"), "machines.json"))
BJ = timezone(timedelta(hours=8))
# 风险从低到高：同分时风险低的先用（用户 2026-12-10 12:33 北京定的比法：能跑→空闲→风险→快和省）
RISK = {"sandbox": 0, "github": 0, "ci": 1, "server": 2, "dev": 3, "local": 4, "prod": 5}

LINUX_PROBE = (
    "echo CORES=$(nproc); echo LOAD=$(cut -d' ' -f1 /proc/loadavg); "
    "echo MEM=$(awk '/MemAvailable/{print int($2/1048576)}' /proc/meminfo); "
    "echo DISK=$(df -Pk {path} | awk 'NR==2{print int($4/1048576)}'); "
    "echo ARCH=$(uname -m); echo BUSY=$(pgrep -cx Runner.Worker || true)"
)
WIN_PROBE = (
    "powershell -NoProfile -Command \""
    "$c=(Get-CimInstance Win32_Processor|Measure-Object NumberOfLogicalProcessors -Sum).Sum;"
    "$l=(Get-CimInstance Win32_Processor|Measure-Object LoadPercentage -Average).Average;"
    "$m=[int]((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1048576);"
    "$d=[int]((Get-PSDrive {drive}).Free/1GB);"
    "$b=@(Get-Process Runner.Worker -ErrorAction SilentlyContinue).Count;"
    "'CORES='+$c;'LOAD='+[math]::Round($c*$l/100,2);'MEM='+$m;'DISK='+$d;'ARCH=x86_64';'BUSY='+$b\""
)


def parse(text):
    out = {}
    for line in text.splitlines():
        if "=" in line:
            k, v = line.strip().split("=", 1)
            try:
                out[k] = float(v) if "." in v else int(v)
            except ValueError:
                out[k] = v
    return out


def in_quiet(quiet, now=None):
    """quiet 形如 "09:00-18:00"（北京），这段时间不派活；可跨午夜。"""
    if not quiet:
        return False
    now = now or datetime.now(BJ)
    a, b = quiet.split("-")
    t = now.strftime("%H:%M")
    return (a <= t < b) if a <= b else (t >= a or t < b)


def probe(m, timeout=12):
    if not m.get("can_run", True):
        return {}  # 规则禁止派活的不连（甲骨文这类连只读也省掉）
    if m.get("kind") in ("sandbox", "github"):
        return {"ONLINE": 1, "BUSY": 0}  # 不用查：各自独立、按需起
    win = m.get("os") == "windows"
    cmd = WIN_PROBE.replace("{drive}", m.get("drive", "C")) if win else LINUX_PROBE.replace("{path}", m.get("path", "/"))
    if m.get("connect") == "local":
        argv = ["sh", "-c", cmd]
    else:
        argv = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "-o", "StrictHostKeyChecking=accept-new"]
        if m.get("port"):
            argv += ["-p", str(m["port"])]
        if m.get("key"):
            argv += ["-i", m["key"]]
        if not m.get("host") or not m.get("user"):
            return {"ONLINE": 0}
        argv += [f"{m['user']}@{m['host']}", cmd]
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except (subprocess.TimeoutExpired, OSError):
        return {"ONLINE": 0}
    if r.returncode != 0:
        return {"ONLINE": 0}
    d = parse(r.stdout)
    d["ONLINE"] = 1
    return d


def judge(m, s, need, now=None):
    """返回 (能不能派, 原因)。"""
    if not m.get("can_run", True):
        return False, "规则禁止派活"
    if need.get("os") and m.get("os", "linux") != need["os"]:
        return False, "系统不对"
    arch = s.get("ARCH") or m.get("arch")
    if need.get("arch") and arch and arch != need["arch"]:
        return False, "架构不对"
    if not s.get("ONLINE"):
        return False, "连不上"
    if in_quiet(m.get("quiet"), now):
        return False, "不碰时段"
    if s.get("BUSY", 0) >= m.get("max_heavy", 1):
        return False, "有重任务在跑"
    cores = s.get("CORES")
    if cores and s.get("LOAD", 0) >= cores:
        return False, "负载高"
    if "MEM" in s and s["MEM"] < need.get("mem", 0):
        return False, "内存不够"
    if "DISK" in s and s["DISK"] < need.get("disk", 0):
        return False, "磁盘不够"
    if m.get("kind") == "github" and m.get("paid"):
        return False, "要花钱，先问用户"
    return True, "空闲"


def rank(rows):
    """能派的在前；再按风险低、免费、核数多、负载低排。"""
    def key(r):
        m, s, ok = r["m"], r["s"], r["ok"]
        return (not ok, RISK.get(m.get("kind"), 9), bool(m.get("paid")),
                -(s.get("CORES") or 0), s.get("LOAD") or 0)
    return sorted(rows, key=key)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=CONFIG)
    ap.add_argument("--os"); ap.add_argument("--arch")
    ap.add_argument("--mem", type=float, default=0); ap.add_argument("--disk", type=float, default=0)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    try:
        machines = json.load(open(a.config))
    except OSError:
        print(f"✖ 没有机器清单 {a.config}（格式见 templates/machines.example.json）"); return 2
    need = {"os": a.os, "arch": a.arch, "mem": a.mem, "disk": a.disk}
    rows = []
    for m in machines:
        s = probe(m)
        ok, why = judge(m, s, need)
        rows.append({"m": m, "s": s, "ok": ok, "why": why})
    rows = rank(rows)
    if a.json:
        print(json.dumps([{"name": r["m"]["name"], "ok": r["ok"], "why": r["why"], **r["s"]} for r in rows], ensure_ascii=False))
        return 0
    print(f"{'机器':<18}{'可派':<6}{'原因':<12}核  负载  内存G 磁盘G 在跑")
    for r in rows:
        s = r["s"]
        print(f"{r['m']['name']:<18}{'✔' if r['ok'] else '✖':<6}{r['why']:<12}"
              f"{s.get('CORES','-')!s:<4}{s.get('LOAD','-')!s:<6}{s.get('MEM','-')!s:<6}{s.get('DISK','-')!s:<6}{s.get('BUSY','-')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
