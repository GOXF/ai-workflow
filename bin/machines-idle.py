#!/usr/bin/env python3
"""查各机器空不空，给「谁空谁跑」挑机器（docs/machine-pick.md）。只读：只跑查看命令，不改任何机器。

用法：python3 bin/machines-idle.py [--os linux|windows] [--arch x86_64|aarch64]
        [--mem 4] [--disk 10] [--json] [--config 路径]
机器清单是服务器私密文件 /root/ops/machines.json（格式见 templates/machines.example.json），不进仓库。
"""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pick import BJ, RISK, LINUX_PROBE, WIN_PROBE, parse, in_quiet, probe, judge, rank  # noqa: F401（测试经本模块取用）

CONFIG = os.environ.get("AIW_MACHINES", os.path.join(os.environ.get("AIW_OPS", "/root/ops"), "machines.json"))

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
