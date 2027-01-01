#!/usr/bin/env python3
"""GOXF CI 领单客户端（2026-12-29 加，配 claimsvc.py；依据：用户 2026-12-29 13:58 北京批 runner 方案 Q6「WZJ 接轻活」、Q7「领单口」）。
没有 GitHub 令牌的机器（WZJ、bot 云电脑）用它：拿领单码向 LLY 领单口要一张一次性 JIT 配置，起官方 runner 接 1 个 job，跑完 runner 自动注销。
用法：claim_client.py [--once] [--light-only]，环境变量：
  CLAIM_URL        领单口基址（如 https://<LLY>/ci-claim/v1）
  CLAIM_CODE_FILE  领单码文件（600，内容不打印）
  CLAIM_WORK       工作目录（默认 ~/.goxf-claim），runner 程序按版本缓存在这里
  CLAIM_SESSION_MIN  bot 会话还剩多少分钟（常驻机器不写，默认 9999）
JIT 配置只经命令行参数交给 run.sh（和 dispatch.py 一样），不写盘、不打印。
2026-12-29 sched2（用户 15:31 北京 G/H）：领单前先看本机 gate（/run/goxf-gate/state.json 新鲜就用；没有就跑同目录 gate.py --once 自检），
不是 OK 或名额 0 就不领；gate 状态随 /claim 交给领单口；runner 以 nice 10 + ionice 空闲级启动；磁盘低于地板时跑完清缓存。"""
import json, os, platform, shutil, subprocess, sys, tarfile, threading, time, urllib.error, urllib.request

URL = os.environ.get("CLAIM_URL", "").rstrip("/")
CODE_FILE = os.environ.get("CLAIM_CODE_FILE", "")
WORK = os.path.expanduser(os.environ.get("CLAIM_WORK", "~/.goxf-claim"))
IDLE_SLEEP, ERR_SLEEP, JOB_MAX = 20, 60, 3 * 3600
LIGHT = False
log = lambda *a: print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


def spec(light_only):
    st = os.statvfs(WORK)
    mem = 0
    try:
        with open("/proc/meminfo") as f:
            mem = next(int(l.split()[1]) for l in f if l.startswith("MemTotal:")) / 1048576
    except (OSError, StopIteration): pass
    arch = "arm64" if platform.machine().lower() in ("aarch64", "arm64") else "x64"
    return {"os": "linux", "arch": arch, "cores": os.cpu_count(), "mem_gb": round(mem, 1),
            "disk_gb": round(st.f_bavail * st.f_frsize / 2**30, 1), "light_only": light_only,
            "session_left_min": float(os.environ.get("CLAIM_SESSION_MIN", "9999")),
            "tools": [t for t in ("node", "python3", "git", "docker", "cargo") if shutil.which(t)]}


GATE_STATE = os.environ.get("GATE_STATE", "/run/goxf-gate/state.json")
def gate_state():
    try:
        with open(GATE_STATE) as f: g = json.load(f)
        if time.time() - g.get("at", 0) < 60: return g
    except (OSError, ValueError): pass
    gp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gate.py")
    if not os.path.exists(gp): return None
    try:
        out = subprocess.run([sys.executable, gp, "--once"], capture_output=True, text=True, timeout=30).stdout
        return json.loads(out.strip().splitlines()[-1])
    except Exception as e:
        log("gate 自检失败", repr(e)); return None


def gate_free(g, light):
    if not g: return 1
    if g.get("state") != "OK": return 0
    f = g.get("free") or {}
    return int(f.get("light", 0) if light else f.get("heavy", f.get("medium", 0)))


def nice_prefix():
    p = []
    if shutil.which("nice"): p += ["nice", "-n", "10"]
    if shutil.which("ionice"): p += ["ionice", "-c3"]
    return p


def post(path, body):
    with open(CODE_FILE) as f: code = f.read().strip()
    req = urllib.request.Request(URL + path, json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": "Bearer " + code, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r: return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"ok": False, "reason": f"http_{e.code}"}


def dist(ver, url):
    """按版本缓存解包好的 runner；首次下载。"""
    d = os.path.join(WORK, f"dist-{ver}")
    if os.path.exists(os.path.join(d, "run.sh")): return d
    tmp, tgz = d + ".tmp", d + ".tgz"
    shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    urllib.request.urlretrieve(url, tgz)
    with tarfile.open(tgz) as t: t.extractall(tmp)
    os.remove(tgz); os.rename(tmp, d)
    for old in os.listdir(WORK):   # 旧版本清掉
        if old.startswith("dist-") and old != f"dist-{ver}" and not old.endswith((".tmp", ".tgz")):
            shutil.rmtree(os.path.join(WORK, old), ignore_errors=True)
    return d


def run_job(r):
    d = os.path.join(WORK, f"job-{r['job_id']}")
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(dist(r["runner_version"], r["runner_url"]), d, symlinks=True)
    cache = os.path.join(WORK, "cache")
    with open(os.path.join(d, ".env"), "w") as f:
        f.write(f"RUNNER_TOOL_CACHE={cache}/toolcache\nnpm_config_cache={cache}/npm\nLANG=C.UTF-8\n")
    started = threading.Event()
    p = subprocess.Popen(nice_prefix() + [os.path.join(d, "run.sh"), "--jitconfig", r["jit_config"]], cwd=d,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    def pump():
        for line in p.stdout:
            if "Running job" in line: started.set()
            if any(k in line for k in ("Running job", "completed with result", "Listening for Jobs", "Error")): log("runner:", line.strip()[:200])
    threading.Thread(target=pump, daemon=True).start()
    log("起编译机", r["repo"], r["job_id"], r.get("job_name"), r.get("tier"))
    try:
        # 起来 60 秒没开跑就停：领的 job 多半被别的编译机接走了，再空等会把之后进队的别的 job（如重活）接过来
        if not started.wait(min(r.get("claim_ttl_s", 600), int(os.environ.get("CLAIM_IDLE_S", "60")))):
            log("没接上 job，结束编译机（领单口会注销它）"); p.terminate()
        # 2026-12-29 sched3：开跑后每 10 秒报一次心跳；领单口对账发现轻活编译机跑了非 light 的 job（领 A 跑 B）会回 kill → 立即结束让 job 重排
        t_end = time.time() + JOB_MAX
        while p.poll() is None and time.time() < t_end:
            try: p.wait(timeout=10); break
            except subprocess.TimeoutExpired: pass
            try:
                if post("/heartbeat", dict(spec(LIGHT), runner=r.get("runner_name", ""))).get("kill"):
                    log("领单口硬拦截：这台轻活编译机开跑的 job 不带 light 标签，立即结束（job 判掉线失败后自动重排）"); p.terminate(); break
            except Exception as e: log("心跳失败", repr(e))
        p.wait(timeout=max(1, t_end - time.time()))
    except subprocess.TimeoutExpired:
        log("超时，结束"); p.kill()
    finally:
        if p.poll() is None: p.terminate()
        try: p.wait(timeout=30)
        except subprocess.TimeoutExpired: p.kill()
        shutil.rmtree(d, ignore_errors=True)
        st = os.statvfs(WORK)
        if st.f_bavail * st.f_frsize < max(0.1 * st.f_blocks * st.f_frsize, float(os.environ.get("CLAIM_DISK_FLOOR_GB", "2")) * 2**30):
            shutil.rmtree(cache, ignore_errors=True); log("磁盘低于地板，已清缓存")
        log("结束并清理", r["repo"], r["job_id"], "rc", p.returncode)


def main(argv):
    if not URL or not CODE_FILE: sys.exit("要设 CLAIM_URL、CLAIM_CODE_FILE")
    os.makedirs(WORK, exist_ok=True)
    global LIGHT
    once, light = "--once" in argv, "--light-only" in argv; LIGHT = light
    while True:
        g = gate_state()
        if gate_free(g, light) < 1:
            if once: log("本机 gate 不让接", g and g.get("state"), g and g.get("reason")); return 1
            time.sleep(IDLE_SLEEP); continue
        try:
            r = post("/claim", dict(spec(light), gate=g) if g else spec(light))
        except Exception as e:
            log("连领单口失败", repr(e)); r = {"ok": False, "reason": "net"}
        if r.get("ok"):
            run_job(r)
            if once: return 0
            continue
        if once: log("没领到", r.get("reason")); return 1
        time.sleep(ERR_SLEEP if r.get("reason") not in ("no_job", "too_fast") else IDLE_SLEEP)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
