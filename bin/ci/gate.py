#!/usr/bin/env python3
"""GOXF CI 本机准入门槛 + 看门狗（Linux：东京 A1、新加坡 WZJ；bot 沙箱用 --once 自检）。
2026-12-29 Hark sched2，依据：用户 15:26 / 15:31 / 15:33 北京（宿主机永远不卡死；自适应保留量；降速→停接→暂停→杀；看门狗）、
work/ci/limits-research.md §1.3/§1.4/§2.1。阈值全在设定文件里（/etc/goxf-gate.json），见 sched-contract.md §6。

每 15 秒采样：PSI（整机 + 业务所在 system.slice）、MemAvailable、磁盘、CPU steal、业务 CPU（整机忙 − CI 切片用量）、
本机健康探测耗时（看门狗）。算出三档状态（OK / HOLD / BLOCK，带回差）和各画像新增名额，写 /run/goxf-gate/state.json（644）。
动作（按顺序，只作用在 CI 切片，不碰业务）：
  1 业务开始等资源（HOLD）→ CI 降速：set-property --runtime CPUQuota/MemoryHigh 调低
  2 BLOCK → 停接（名额 0）+ 进一步降速
  3 BLOCK 持续 ≥ freeze_after 秒，或看门狗判定变慢，或可用内存 < 地板 → 暂停 CI（cgroup.freeze=1）
  4 暂停后仍 BLOCK ≥ kill_after 秒，或可用内存 < 地板一半 → 杀 CI（systemctl kill 各 job 子单元）
  恢复：连续 2 次采样低于 HOLD 阈值一半 → 解冻、恢复配额。
保留量（给业务留的）= max(10%, 业务近 7 天 P95 + 5%)；历史不足 24 小时用 25%。每小时按历史重算（至少每天一次）。"""
import json, os, socket, subprocess, sys, time, urllib.request

CONF = os.environ.get("GOXF_GATE_CONF", "/etc/goxf-gate.json")
DEFAULT = {
    "name": "host", "ci_slice": "goxfci.slice", "biz_cgroup": "system.slice", "job_glob": "goxf-ci-job-",
    "disks": ["/"], "disk_floor_gb": 5, "mem_floor_gb": 0.3, "static_max": 1,
    "profiles": {"heavy": {"c": 2, "m": 4, "d": 6}, "light": {"c": 0.5, "m": 0.3, "d": 0.5}},
    "reserve_min": 0.10, "reserve_nohist": 0.25, "reserve_margin": 0.05, "hist_min_h": 24,
    "hold": {"cpu60": 25, "mem60": 3, "io60": 10, "steal": 10},
    "block": {"cpu10": 50, "mem10": 10, "memfull10": 2, "io10": 25, "iofull10": 5, "biz_mem10": 5},
    "quota": {"normal": "300%", "slow": "150%", "block": "50%"}, "mem_high": {"normal": "11G", "slow": "8G"},
    "freeze_after": 60, "kill_after": 120,
    "health": [], "health_slow_s": 2.0, "health_factor": 5.0,
    "state_dir": "/var/lib/goxf-gate", "out": "/run/goxf-gate/state.json", "interval": 15, "act": True,
}
CG = "/sys/fs/cgroup"


def load_conf(path=CONF):
    c = dict(DEFAULT)
    try:
        with open(path) as f: c.update(json.load(f))
    except OSError: pass
    return c


def rd(p, d=""):
    try:
        with open(p) as f: return f.read()
    except OSError: return d


def psi(path):
    """返回 {'some10','some60','full10','full60'}，读不到为 0。"""
    out = {"some10": 0.0, "some60": 0.0, "full10": 0.0, "full60": 0.0}
    for line in rd(path).splitlines():
        kind, *kv = line.split()
        for x in kv:
            k, _, v = x.partition("=")
            if k in ("avg10", "avg60"): out[kind + k[3:]] = float(v)
    return out


def meminfo():
    m = {}
    for line in rd("/proc/meminfo").splitlines():
        k, _, v = line.partition(":")
        if v.strip(): m[k] = int(v.split()[0]) / 1048576   # GB
    return m


def cpustat():
    f = rd("/proc/stat").splitlines()[0].split()[1:]
    v = [int(x) for x in f]
    idle = v[3] + (v[4] if len(v) > 4 else 0); steal = v[7] if len(v) > 7 else 0
    return sum(v[:8]), idle, steal


def cg_usage_s(cg):
    for line in rd(f"{CG}/{cg}/cpu.stat").splitlines():
        if line.startswith("usage_usec"): return int(line.split()[1]) / 1e6
    return 0.0


def cg_anon_gb(cg):
    for line in rd(f"{CG}/{cg}/memory.stat").splitlines():
        if line.startswith("anon "): return int(line.split()[1]) / 2**30
    return 0.0


def disks(paths):
    out = []
    for p in paths:
        try:
            st = os.statvfs(p); out.append((p, st.f_bavail * st.f_frsize / 2**30, st.f_blocks * st.f_frsize / 2**30))
        except OSError: pass
    return out


def probe(h, timeout=10):
    """一次健康探测的耗时（秒）；失败返回 timeout。tcp: 连上并读到首字节（ssh 横幅）或仅连上；url: 拿到任何 HTTP 回应。"""
    t = time.monotonic()
    try:
        if "tcp" in h:
            host, port = h["tcp"].rsplit(":", 1)
            with socket.create_connection((host, int(port)), timeout=timeout) as s:
                if h.get("banner"): s.settimeout(timeout); s.recv(16)
        else:
            try: urllib.request.urlopen(urllib.request.Request(h["url"], method="GET"), timeout=timeout).read(64)
            except urllib.error.HTTPError: pass   # 404/405 也算有回应
        return time.monotonic() - t
    except Exception:
        return float(timeout)


def pct(vals, q):
    if not vals: return None
    v = sorted(vals); return v[min(len(v) - 1, int(q * (len(v) - 1) + 0.5))]


class Gate:
    def __init__(self, c, now=time.time):
        self.c, self.now = c, now
        self.state, self.reason, self.clean = "HOLD", "启动", 0
        self.block_since = self.frozen_since = None
        self.frozen = False; self.quota = None
        self.prev = None; self.base = {}; self.slow = {}
        self.hist_path = os.path.join(c["state_dir"], "hist.jsonl")
        self.last_hist = 0; self.res_at = 0; self.reserve = None

    # ---- 保留量（自适应）----
    def update_reserve(self, N, T):
        c = self.c
        rows = []
        cut = self.now() - 7 * 86400
        for line in rd(self.hist_path).splitlines():
            try:
                r = json.loads(line)
                if r["t"] >= cut: rows.append(r)
            except (ValueError, KeyError): pass
        span_h = (rows[-1]["t"] - rows[0]["t"]) / 3600 if len(rows) > 1 else 0
        if span_h < c["hist_min_h"]:
            self.reserve = {"cpu": c["reserve_nohist"] * N, "mem": c["reserve_nohist"] * T, "nohist": True,
                            "src": f"无足够历史（{span_h:.1f} 小时），整机留 {c['reserve_nohist']:.0%} 余量"}
        else:
            pc, pm = pct([r["bc"] for r in rows], 0.95), pct([r["bm"] for r in rows], 0.95)
            self.reserve = {"cpu": max(c["reserve_min"] * N, pc + c["reserve_margin"] * N),
                            "mem": max(c["reserve_min"] * T, pm + c["reserve_margin"] * T),
                            "src": f"近 7 天业务 P95：CPU {pc:.2f} 核、内存 {pm:.2f}G（+{c['reserve_margin']:.0%}）"}
        # 只留 7 天
        if rows and len(rows) * 1.2 < sum(1 for _ in rd(self.hist_path).splitlines()):
            tmp = self.hist_path + ".tmp"
            with open(tmp, "w") as f: f.write("".join(json.dumps(r) + "\n" for r in rows))
            os.replace(tmp, self.hist_path)
        self.res_at = self.now()

    # ---- 采样 ----
    def sample(self):
        c = self.c; ci, biz = c["ci_slice"], c["biz_cgroup"]
        m = meminfo(); T, A = m.get("MemTotal", 1), m.get("MemAvailable", 0)
        tot, idle, steal = cpustat(); ci_s = cg_usage_s(ci); t = time.monotonic()
        N = os.cpu_count() or 1
        if self.prev:
            dt_tot = max(1, tot - self.prev[0]); dt = max(0.1, t - self.prev[4])
            busy = (dt_tot - (idle - self.prev[1]) - (steal - self.prev[2])) / dt_tot * N
            st_pct = 100.0 * (steal - self.prev[2]) / dt_tot
            ci_cores = max(0.0, (ci_s - self.prev[3]) / dt)
        else:
            busy = st_pct = ci_cores = 0.0
        self.prev = (tot, idle, steal, ci_s, t)
        ci_mem = cg_anon_gb(ci)
        s = {"N": N, "T": T, "avail": A, "steal": st_pct, "ci_cores": ci_cores, "ci_mem": ci_mem,
             "biz_cores": max(0.0, busy - ci_cores), "biz_mem": max(0.0, T - A - ci_mem),
             "cpu": psi(f"{CG}/{biz}/cpu.pressure") if os.path.exists(f"{CG}/{biz}/cpu.pressure") else psi("/proc/pressure/cpu"),
             "io": psi(f"{CG}/{biz}/io.pressure") if os.path.exists(f"{CG}/{biz}/io.pressure") else psi("/proc/pressure/io"),
             "mem": psi("/proc/pressure/memory"), "biz_memp": psi(f"{CG}/{biz}/memory.pressure"),
             "disks": disks(c["disks"]), "running": self.running()}
        s["health"] = {h["name"]: round(probe(h), 3) for h in c["health"]}
        return s

    def running(self):
        """在跑的 CI job 数：CI 切片下 job 子单元个数（没有子单元时数 Runner.Listener 进程）。"""
        d = f"{CG}/{self.c['ci_slice']}"
        try: n = sum(1 for x in os.listdir(d) if x.startswith(self.c["job_glob"]))
        except OSError: n = 0
        if n: return n
        try: return int(subprocess.run(["pgrep", "-c", "-f", "bin/Runner.Listener"], capture_output=True, text=True).stdout.strip() or 0)
        except Exception: return 0

    # ---- 看门狗 ----
    def watchdog(self, s):
        """任一健康探测耗时 > max(health_slow_s, health_factor × 基线) 连续 2 次 → 慢。基线 = 最近正常值的指数平均。"""
        slow = []
        for name, v in s["health"].items():
            b = self.base.get(name)
            lim = max(self.c["health_slow_s"], self.c["health_factor"] * b) if b else self.c["health_slow_s"] * 2
            if v > lim:
                self.slow[name] = self.slow.get(name, 0) + 1
                if self.slow[name] >= 2: slow.append(f"{name} {v:.1f}s")
            else:
                self.slow[name] = 0
                self.base[name] = v if b is None else 0.8 * b + 0.2 * v
        return slow

    # ---- 判档 ----
    def decide(self, s):
        c, H, B = self.c, self.c["hold"], self.c["block"]
        R = self.reserve
        floor = c["mem_floor_gb"]
        disk_low = [p for p, free, size in s["disks"] if free < max(c["reserve_min"] * size, c["disk_floor_gb"])]
        blk = []
        if s["mem"]["some10"] > B["mem10"]: blk.append(f"内存压力 some {s['mem']['some10']}")
        if s["mem"]["full10"] > B["memfull10"]: blk.append(f"内存压力 full {s['mem']['full10']}")
        if s["io"]["some10"] > B["io10"] or s["io"]["full10"] > B["iofull10"]: blk.append(f"业务 IO 压力 {s['io']['some10']}/{s['io']['full10']}")
        if s["cpu"]["some10"] > B["cpu10"]: blk.append(f"业务 CPU 压力 {s['cpu']['some10']}")
        if s["biz_memp"]["some10"] > B["biz_mem10"]: blk.append(f"业务内存压力 {s['biz_memp']['some10']}")
        if s["avail"] < max(floor, c["reserve_min"] * s["T"]): blk.append(f"可用内存 {s['avail']:.2f}G 低于下限")
        if disk_low: blk.append("磁盘余量低 " + ",".join(disk_low))
        wd = self.watchdog(s)
        if wd: blk.append("看门狗：响应变慢 " + ",".join(wd))
        hold = []
        if s["cpu"]["some60"] > H["cpu60"]: hold.append(f"业务 CPU 压力60 {s['cpu']['some60']}")
        if s["mem"]["some60"] > H["mem60"]: hold.append(f"内存压力60 {s['mem']['some60']}")
        if s["io"]["some60"] > H["io60"]: hold.append(f"业务 IO 压力60 {s['io']['some60']}")
        if s["steal"] > H["steal"]: hold.append(f"steal {s['steal']:.0f}%")
        if s["biz_cores"] > s["N"] - R["cpu"]: hold.append(f"业务 CPU {s['biz_cores']:.1f} 核超预算")
        calm = (s["cpu"]["some60"] < H["cpu60"] / 2 and s["mem"]["some60"] < H["mem60"] / 2
                and s["io"]["some60"] < H["io60"] / 2 and not hold and not blk)
        prev = self.state
        if blk: state, reason = "BLOCK", "；".join(blk); self.clean = 0
        elif hold: state, reason = "HOLD", "；".join(hold); self.clean = 0
        else:
            self.clean = self.clean + 1 if calm else 0
            state, reason = ("OK", "正常") if (prev == "OK" or self.clean >= 2) else ("HOLD", "回差：等连续 2 次平稳")
        self.state, self.reason = state, reason
        # 名额：min(CPU、内存、磁盘预算 / 画像, 静态上限 − 在跑)
        n_eff = s["N"] * (1 - s["steal"] / 100)
        if R.get("nohist"):   # 没历史：保守，整机额外留 25%（不管业务现在用了多少）
            head_cpu, head_mem = R["cpu"], max(floor, R["mem"])
        else:                 # 有历史：留到「业务 P95 + 余量」，且不少于 10%
            head_cpu = max(c["reserve_min"] * s["N"], R["cpu"] - s["biz_cores"])
            head_mem = max(floor, c["reserve_min"] * s["T"], R["mem"] - s["biz_mem"])
        C = n_eff - s["biz_cores"] - s["ci_cores"] - head_cpu
        M = s["avail"] - head_mem
        D = min([free - max(c["reserve_min"] * size, c["disk_floor_gb"]) for _, free, size in s["disks"]] or [99])
        free = {}
        for name, p in c["profiles"].items():
            n = int(min(C // p["c"], M // p["m"], D // p["d"], c["static_max"] - s["running"]))
            free[name] = max(0, n) if state == "OK" else 0
        return {"budget": {"cpu": round(C, 2), "mem": round(M, 2), "disk": round(D, 1),
                           "head_cpu": round(head_cpu, 2), "head_mem": round(head_mem, 2)}, "free": free, "watchdog": wd}

    # ---- 动作 ----
    def sh(self, *a):
        if not self.c["act"]: return
        subprocess.run(list(a), capture_output=True, timeout=20)

    def set_quota(self, level):
        if level == self.quota: return
        q, mh = self.c["quota"], self.c["mem_high"]
        self.sh("systemctl", "set-property", "--runtime", self.c["ci_slice"], f"CPUQuota={q[level]}",
                f"MemoryHigh={mh['slow'] if level != 'normal' else mh['normal']}")
        self.quota = level

    def freeze(self, on):
        if on == self.frozen: return
        try:
            if self.c["act"]:
                with open(f"{CG}/{self.c['ci_slice']}/cgroup.freeze", "w") as f: f.write("1" if on else "0")
        except OSError: pass
        self.frozen = on; self.frozen_since = self.now() if on else None

    def kill_ci(self):
        d = f"{CG}/{self.c['ci_slice']}"
        units = [x for x in os.listdir(d) if x.startswith(self.c["job_glob"])] if os.path.isdir(d) else []
        self.freeze(False)
        for u in units: self.sh("systemctl", "kill", "--signal=SIGKILL", u)
        return units

    def act(self, s, r):
        now, log = self.now(), []
        st = self.state
        self.block_since = (self.block_since or now) if st == "BLOCK" else None
        if st == "OK": self.set_quota("normal"); self.freeze(False)
        elif st == "HOLD":
            self.set_quota("slow")
            if not r["watchdog"]: self.freeze(False)
        else:
            self.set_quota("block")
            severe = r["watchdog"] or s["avail"] < self.c["mem_floor_gb"] or now - self.block_since >= self.c["freeze_after"]
            if severe and s["running"]: self.freeze(True); log.append("暂停 CI")
            if self.frozen and (now - (self.frozen_since or now) >= self.c["kill_after"] or s["avail"] < self.c["mem_floor_gb"] / 2):
                log.append("杀 CI " + ",".join(self.kill_ci()))
        return log

    def step(self):
        s = self.sample()
        if self.reserve is None or self.now() - self.res_at > 3600: self.update_reserve(s["N"], s["T"])
        r = self.decide(s)
        acts = self.act(s, r)
        if self.c["act"] and ((self.now() - self.last_hist >= 60 and s["running"] == 0) or self.now() - self.last_hist >= 300):
            # 业务画像：CI 不在跑时的采样更干净；在跑时也记（扣掉了 CI 切片用量）
            os.makedirs(self.c["state_dir"], exist_ok=True)
            with open(self.hist_path, "a") as f: f.write(json.dumps({"t": int(self.now()), "bc": round(s["biz_cores"], 3), "bm": round(s["biz_mem"], 3)}) + "\n")
            self.last_hist = self.now()
        out = {"at": int(self.now()), "name": self.c["name"], "state": self.state, "reason": self.reason, "free": r["free"],
               "running": s["running"], "frozen": self.frozen, "quota": self.quota, "actions": acts, "budget": r["budget"],
               "reserve": {k: (round(v, 2) if isinstance(v, float) else v) for k, v in self.reserve.items()},
               "m": {"avail_gb": round(s["avail"], 2), "total_gb": round(s["T"], 2), "biz_cores": round(s["biz_cores"], 2),
                     "ci_cores": round(s["ci_cores"], 2), "steal": round(s["steal"], 1), "psi_cpu": s["cpu"], "psi_mem": s["mem"],
                     "psi_io": s["io"], "disks": [(p, round(f, 1)) for p, f, _ in s["disks"]], "health": s["health"]}}
        return out


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f: json.dump(data, f, ensure_ascii=False)
    os.chmod(tmp, 0o644); os.replace(tmp, path)


def main(argv):
    c = load_conf()
    if "--once" in argv:   # bot 沙箱自检：采两次，不动作，打印名额
        c["act"] = False; c["hist_min_h"] = 10**9
        if not os.path.exists(CONF):   # bot 沙箱默认画像：2 核 8G、/tmp 小盘
            c.update(name="bot", disks=[os.environ.get("CLAIM_WORK", "/tmp")], disk_floor_gb=2, static_max=1,
                     profiles={"heavy": {"c": 1.5, "m": 3, "d": 3}, "light": {"c": 0.5, "m": 0.3, "d": 0.5}})
        g = Gate(c); g.sample(); time.sleep(3); g.clean = 2; g.state = "OK"
        print(json.dumps(g.step(), ensure_ascii=False)); return
    g = Gate(c); last = None
    while True:
        try:
            out = g.step(); write(c["out"], out)
            key = (out["state"], out["frozen"], tuple(out["actions"]))
            if key != last: print(time.strftime("%F %T"), out["state"], out["reason"], out["free"], out["actions"], flush=True); last = key
        except Exception as e:
            print(time.strftime("%F %T"), "出错", repr(e), flush=True)
        time.sleep(c["interval"])


if __name__ == "__main__":
    main(sys.argv)
