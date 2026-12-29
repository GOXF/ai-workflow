#!/usr/bin/env python3
"""GOXF CI 领单客户端（2026-12-29 加，配 claimsvc.py；依据：用户 2026-12-29 13:58 北京批 runner 方案 Q6「WZJ 接轻活」、Q7「领单口」）。
没有 GitHub 令牌的机器（WZJ、bot 云电脑）用它：拿领单码向 LLY 领单口要一张一次性 JIT 配置，起官方 runner 接 1 个 job，跑完 runner 自动注销。
用法：claim_client.py [--once] [--light-only]，环境变量：
  CLAIM_URL        领单口基址（如 https://<LLY>/ci-claim/v1）
  CLAIM_CODE_FILE  领单码文件（600，内容不打印）
  CLAIM_WORK       工作目录（默认 ~/.goxf-claim），runner 程序按版本缓存在这里
  CLAIM_SESSION_MIN  bot 会话还剩多少分钟（常驻机器不写，默认 9999）
JIT 配置只经命令行参数交给 run.sh（和 dispatch.py 一样），不写盘、不打印。"""
import json, os, platform, shutil, subprocess, sys, tarfile, threading, time, urllib.error, urllib.request

URL = os.environ.get("CLAIM_URL", "").rstrip("/")
CODE_FILE = os.environ.get("CLAIM_CODE_FILE", "")
WORK = os.path.expanduser(os.environ.get("CLAIM_WORK", "~/.goxf-claim"))
IDLE_SLEEP, ERR_SLEEP, JOB_MAX = 20, 60, 3 * 3600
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
    p = subprocess.Popen([os.path.join(d, "run.sh"), "--jitconfig", r["jit_config"]], cwd=d,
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
        p.wait(timeout=JOB_MAX)
    except subprocess.TimeoutExpired:
        log("超时，结束"); p.kill()
    finally:
        if p.poll() is None: p.terminate()
        try: p.wait(timeout=30)
        except subprocess.TimeoutExpired: p.kill()
        shutil.rmtree(d, ignore_errors=True)
        log("结束并清理", r["repo"], r["job_id"], "rc", p.returncode)


def main(argv):
    if not URL or not CODE_FILE: sys.exit("要设 CLAIM_URL、CLAIM_CODE_FILE")
    os.makedirs(WORK, exist_ok=True)
    once, light = "--once" in argv, "--light-only" in argv
    while True:
        try:
            r = post("/claim", spec(light))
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
