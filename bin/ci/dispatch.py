#!/usr/bin/env python3
"""服务器编译机调度：每分钟看 GOXF 所有私有仓库，有等本机标签（主服务器 goxf-server，东京 A1 goxf-a1，见 settings.py）编译机的任务，就临时注册一次性编译机去跑，跑完自动注销、删工作目录。
令牌读 /root/keys/github-pat.txt（只在内存里用）；任务以 ci 用户运行，读不到 /root。重任务个数按设定（可按内存与负载动态派，见 settings.py）。
开发机改派（2026-12-02，计划见仓库 docs/plans/scheduler.md）：项目登记的开发机编译机连续离线超过 10 分钟，
服务器临时起一次性编译机、带上开发机的标签把排给它的任务接走；标了 windows 的任务接不了，只提醒。
仓库 -> 开发机的对应放服务器私密配置 /data/ci/config.json：
{"dev_runners": {"<仓库>": {"label": "<标签>", "reassign": true}}}。reassign 只在项目确认任务在 Linux 也能跑后才写 true
（例如 Windows 专属步骤都有 if: runner.os == 'Windows'）；写成字符串 "<标签>" 等于只看在线、不改派。
不改派名单（2026-12-13 加）：同一文件写 "no_reassign": ["<仓库>" 或 "<仓库>:<任务名开头>"]，匹配的任务 A1 改派、开发机改派都不接，
留在原定标签的队里等那台机器；默认空。直接写本机标签的任务、溢出层（转公开交 GitHub）不受影响。
收尾（2026-12-13 加，bin/ci/reap.py）：GitHub 已结束、本机编译机超 90 秒还没退出的任务，结束进程树、释放名额。
提醒写 /root/ops/ALERTS.md（不弹窗，Hark 教训检查发现非空即处理时带给用户）。
东京 A1 改派（2026-12-09 加，依据：全流程走查，用户 2026-12-09 21:11 北京批）：只有主服务器做。A1 不报心跳，
看 goxf-a1 任务：排队超 A1_GRACE 秒还没有 A1 自己的编译机在线就算这一轮离线；连续离线超 10 分钟写一条提醒（恢复再写一条），
然后把排队超 A1_GRACE 的 goxf-a1 任务临时改派服务器（标了 ARM64、Windows 的不接，只提醒）。"""
import json, os, shutil, subprocess, sys, threading, time, urllib.request, urllib.error, tarfile, calendar
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import overflow, stuck, settings, pickwatch, bridgerun, reap
S = settings.load()   # 机器设定：标签、并发、私密配置路径、架构（见 settings.py，默认 = 主服务器原值）

BASE = "/data/ci"
DIST = f"{BASE}/runner-dist"
JOBS = f"{BASE}/jobs"
CACHE = f"{BASE}/cache"
LABEL = S["label"]
PEERS = S["peer_labels"]   # 别台编译机的标签
PRIMARY = S["role"] == "primary"
ARCH = S["arch"]          # x64 / arm64：决定下载哪个编译机程序、编译机带哪个架构标签
PICK = "ci-pick"   # 只做几秒判断的任务（如「选编译机」）：编译机只带这个标签，接不走重任务，所以不用等同仓库重任务先派
OWNER = "GOXF"
TOKEN_FILE = S["token_file"]
POLL = 60
STATUS = f"{BASE}/status.json"   # 给 ci 用户读的排队状态（不含令牌），仓库流程里的「选编译机」读它
CONFIG = S["config"]
ALERTS = S["alerts"]
OFFLINE_AFTER = 600   # 原定机器不在机器清单里时的旧判断：离线超过这么多秒才改派
GRACE = 120   # 谁空谁跑（2026-12-10 用户批 #134）：排队超过这么多秒、原定机器忙或连不上就接走
def load_config():
    try:
        with open(CONFIG) as f: return json.load(f)
    except FileNotFoundError: return {}
CFG = load_config()
DEV_RUNNERS = CFG.get("dev_runners", {}) if PRIMARY else {}   # 仓库 -> 它自有常驻编译机（开发机）
def dev_label(repo):
    v = DEV_RUNNERS.get(repo); return v.get("label") if isinstance(v, dict) else v
def dev_reassign(repo):
    v = DEV_RUNNERS.get(repo); return isinstance(v, dict) and v.get("reassign") is True
NO_REASSIGN = CFG.get("no_reassign", []) if PRIMARY else []   # 主服务器不改派接走的任务（2026-12-13 加，见 reap 同 PR）
def no_reassign(repo, job):
    """私密配置 "no_reassign": ["<仓库>" 或 "<仓库>:<任务名开头>"]：A1、开发机改派都跳过，任务继续等原定机器。"""
    name = job.get("name") or ""
    return any(e == repo or (e.startswith(repo + ":") and name.startswith(e[len(repo) + 1:])) for e in NO_REASSIGN)
MAX_TOTAL = S["max_total"]   # 同时最多几个任务（主服务器 3）
MAX_HEAVY = S["max_heavy"]   # 吃内存的任务（没标 light 的）一次最多几个（主服务器 1）
log = lambda *a: print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)

def mem_avail_gb():
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemAvailable:"): return int(line.split()[1]) / 1048576
    except OSError: pass
    return None

def room_for_heavy(per=None, reserve=None, mem=None, load=None, cores=None):
    """按容量派（2026-12-13 加）：本机此刻还放得下一个重任务吗。per=0 不看内存（老行为）。
    刚开的任务还没吃满内存，所以同一轮最多新开一个重任务（见 main），下一轮再看。"""
    per = S["mem_per_heavy_gb"] if per is None else per
    if not per: return True
    reserve = S["mem_reserve_gb"] if reserve is None else reserve
    mem = mem_avail_gb() if mem is None else mem
    if mem is not None and mem - reserve < per: return False
    cores = cores or settings.cpu_count()
    if load is None:
        try: load = os.getloadavg()[0]
        except OSError: load = 0
    return load < cores

def alert(msg):
    import datetime
    t = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
    log("提醒", msg)
    try:
        with open(ALERTS, "a") as f: f.write(f"- {t} 北京 · {msg}\n")
    except OSError as e: log("写提醒失败", repr(e))

_devnull_warned = False
def check_devnull():
    """/dev/null 不是字符设备（被写成普通文件）时编译机一启动就 Permission denied：提醒一次，不自动修（2026-12-06 加，依据：教训 2026-12-06 一条，用户 2026-12-06 12:04 北京批）。"""
    global _devnull_warned
    import stat
    try: bad = not stat.S_ISCHR(os.stat("/dev/null").st_mode)
    except OSError: bad = True
    if bad and not _devnull_warned:
        alert("/dev/null 不是字符设备（编译会报 Permission denied）：先查谁写的，再 rm -f /dev/null && mknod -m 666 /dev/null c 1 3")
    _devnull_warned = bad

def is_heavy(kind):
    """kind：False 重任务，True 轻任务，PICK 选编译机，("dev", 标签) 改派来的开发机任务（按重任务算）。"""
    return kind is False or isinstance(kind, tuple)

class DevWatch:
    """记各开发机从什么时候开始离线；离线超过 OFFLINE_AFTER 才算「要改派」，状态变化时提醒一次。
    msgs=(离线提醒, 恢复提醒) 给东京 A1 用（2026-12-09 加）；不给就是开发机的说法。"""
    def __init__(self, now=time.time, msgs=None): self.since, self.now, self.warned, self.msgs = {}, now, set(), msgs
    def update(self, states):
        for repo, st in states.items():
            if st.get("unknown"): continue
            if st.get("online"):
                if repo in self.since and self.since[repo] is None:
                    alert(self.msgs[1] if self.msgs else f"{repo} 开发机编译机恢复在线，停止改派")
                self.since.pop(repo, None)
            else:
                first = repo not in self.since
                if first: self.since[repo] = self.now()
                elif self.since[repo] is not None and self.now() - self.since[repo] >= OFFLINE_AFTER:
                    alert(self.msgs[0] if self.msgs else f"{repo} 开发机编译机离线超过 {OFFLINE_AFTER // 60} 分钟，" + ("Linux 任务改派服务器" if dev_reassign(repo) else "没登记改派，任务继续等"))
                    self.since[repo] = None   # None = 已确认离线
    def offline(self, repo): return repo in self.since and self.since[repo] is None

A1 = "goxf-a1" if PRIMARY and "goxf-a1" in PEERS else None   # 东京 A1 的标签；只有主服务器替它接
A1_GRACE = 180   # 旧判断用：A1 空着时 1 分钟内就会接走；排队超过这么久没人接才算它没在干活
a1watch = DevWatch(msgs=(f"东京 A1 编译机离线超过 {OFFLINE_AFTER // 60} 分钟，goxf-a1 任务临时改派服务器（ARM64、Windows 任务不接）",
                         "东京 A1 编译机恢复在线，停止改派"))
PW = pickwatch.PickWatch(enabled=PRIMARY)   # 原定机器空不空（谁空谁跑，#134）
A1_JOBS = []   # [(仓库, 排队秒数)]：本轮看到的 goxf-a1 排队任务

def job_age(job):
    c = job.get("created_at")
    return time.time() - calendar.timegm(time.strptime(c, "%Y-%m-%dT%H:%M:%SZ")) if c else 0

def a1_state(runners_of, repos=()):
    """这一轮 A1 在不在：有 A1 自己注册的编译机在线 = 在线；有 goxf-a1 任务排队超 A1_GRACE 却没看到 = 离线；都没有 = 不知道（不计时）。
    runners_of(仓库) 返回该仓库的编译机列表；只在有 goxf-a1 排队任务时才查，有超时的再查其余私有库（A1 可能在别的仓库忙）。"""
    if not A1_JOBS: return {"unknown": True}
    mine, first = S["name_prefix"] + "-", sorted({r for r, _ in A1_JOBS})
    stale = any(a > A1_GRACE for _, a in A1_JOBS)
    for repo in first + ([r for r in repos if r not in first] if stale else []):
        for r in runners_of(repo):
            if r["status"] == "online" and not r["name"].startswith(mine) and A1 in [l["name"] for l in r["labels"]]:
                return {"online": True}
    return {"online": False} if stale else {"unknown": True}

def classify(repo, job, watch):
    """排队中的一个任务该怎么派：返回 kind，或 None 表示服务器不接。"""
    labels = job["labels"]
    if PICK in labels: return PICK
    if LABEL in labels: return "light" in labels
    if no_reassign(repo, job):
        if job["id"] not in watch.warned and (A1 in labels or dev_label(repo) in labels):
            watch.warned.add(job["id"]); log("登记了不改派主服务器，继续等原定机器", repo, job["id"])
        return None
    if A1 and A1 in labels and PW.take(A1, a1watch.offline(A1) and job_age(job) > A1_GRACE, job_age(job), GRACE):
        if any(l.lower() in ("windows", "arm64") for l in labels):
            if job["id"] not in a1watch.warned:
                a1watch.warned.add(job["id"]); alert(f"{repo} 任务 {job['id']} 只能在 ARM64/Windows 跑，A1 离线，接不了，继续等")
            return None
        return ("a1", tuple(labels))
    dev = dev_label(repo)
    if dev and dev in labels and dev_reassign(repo) and PW.take(dev, watch.offline(repo), job_age(job), GRACE):
        if any(l.lower() == "windows" for l in labels):
            if job["id"] not in watch.warned:
                watch.warned.add(job["id"]); alert(f"{repo} 任务 {job['id']} 只能在 Windows 跑，开发机离线，接不了，继续等")
            return None
        return ("dev", tuple(labels))
    return None

def token():
    with open(TOKEN_FILE) as f:
        return f.read().strip()

def api(method, path, body=None):
    req = urllib.request.Request("https://api.github.com" + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": "Bearer " + token(), "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "goxf-ci"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"null")

_repos, _repos_at = [], 0
def private_repos():
    global _repos, _repos_at
    if time.time() - _repos_at > 600:
        out, page = [], 1
        while True:
            rs = api("GET", f"/user/repos?affiliation=owner&per_page=100&page={page}")
            out += [r["name"] for r in rs if r["private"] and not r["archived"] and r["owner"]["login"] == OWNER]
            if len(rs) < 100: break
            page += 1
        _repos, _repos_at = out, time.time()
    return _repos

watch = DevWatch()
JOBINFO = {}   # job_id -> {"age", "event", "run", "pr"}：给溢出层用
DEV_QUEUED = []   # [(仓库, job_id)]：排给开发机、服务器不接的任务
QUEUED_RUNS = []  # [(仓库, run)]：本轮看到的排队中的运行，给 stuck 查卡住的
PEER_RUNS = set() # 有任务排给别台编译机的运行：stuck 不当它「看不见」
WIN_QUEUED = []   # [(排队时间, 仓库, job_id, 标签)]：只有桥的 Windows 机器能接的排队任务（bridgerun.py，2026-12-13）
RECENT_N = 20     # 另看最近这么多条运行（不带 status 筛选）

def candidate_runs(repo):
    """要看的运行：status=queued / in_progress 筛选，再补最近 RECENT_N 条里没结束的。
    2026-12-05 加，依据：教训 2026-12-04 status=queued 筛选查不到一条排队中的运行，调度没派。"""
    runs = {}
    for st in ("queued", "in_progress"):
        for run in api("GET", f"/repos/{OWNER}/{repo}/actions/runs?status={st}&per_page=10")["workflow_runs"]:
            runs[run["id"]] = run
    for run in api("GET", f"/repos/{OWNER}/{repo}/actions/runs?per_page={RECENT_N}")["workflow_runs"]:
        if run.get("status") in ("queued", "in_progress"): runs.setdefault(run["id"], run)
    for run in runs.values():
        if run.get("status") == "queued": QUEUED_RUNS.append((repo, run))
    return list(runs.values())

def waiting_jobs(repo):
    """返回 [(排队时间, 仓库, job_id, 是否轻任务)]。一个 run 的第一个任务开跑后 run 就是 in_progress，所以两种都看（见 candidate_runs）。"""
    out = []
    for run in candidate_runs(repo):
        for j in api("GET", f"/repos/{OWNER}/{repo}/actions/runs/{run['id']}/jobs?filter=latest")["jobs"]:
            if j["status"] == "queued":
                if PEERS & set(j["labels"]): PEER_RUNS.add(run["id"])
                if A1 and A1 in j["labels"]: A1_JOBS.append((repo, job_age(j)))
                kind = classify(repo, j, watch)
                if PRIMARY and BR.machines and kind is None and bridgerun.accepts(
                        j["labels"], dev_label(repo), watch.offline(repo) or job_age(j) > GRACE):
                    WIN_QUEUED.append((j.get("created_at") or "", repo, j["id"], list(j["labels"])))
                    PEER_RUNS.add(run["id"])   # 有机器能接，stuck 不当它「看不见」
                mine = dev_label(repo) in j["labels"]   # 排给开发机、服务器这轮不接的：开发机忙或离线，也给溢出层看
                if kind is not None or mine:
                    if kind is not None: out.append((j.get("created_at") or "", repo, j["id"], kind))
                    else: DEV_QUEUED.append((repo, j["id"]))
                    c = j.get("created_at")
                    JOBINFO[j["id"]] = {"age": time.time() - calendar.timegm(time.strptime(c, "%Y-%m-%dT%H:%M:%SZ")) if c else 0,
                                        "event": run["event"], "run": run["id"],
                                        "pr": (run.get("pull_requests") or [{}])[0].get("number")}
    return out

_ver_at = 0
def ensure_dist():
    """装好/更新编译机程序（每天看一次新版本）。"""
    global _ver_at
    if os.path.exists(f"{DIST}/run.sh") and time.time() - _ver_at < 86400:
        return
    _ver_at = time.time()
    rel = api("GET", "/repos/actions/runner/releases/latest")
    ver = rel["tag_name"].lstrip("v")
    cur = open(f"{DIST}/.version").read().strip() if os.path.exists(f"{DIST}/.version") else ""
    if cur == ver: return
    url = f"https://github.com/actions/runner/releases/download/v{ver}/actions-runner-linux-{ARCH}-{ver}.tar.gz"
    log("下载编译机程序", ver)
    tmp = f"{BASE}/runner-new"
    shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    tgz = f"{tmp}.tgz"
    urllib.request.urlretrieve(url, tgz)
    with tarfile.open(tgz) as t: t.extractall(tmp)
    os.remove(tgz)
    with open(f"{tmp}/.version", "w") as f: f.write(ver)
    with open(f"{tmp}/.env", "w") as f:   # 缓存都放 /data/ci/cache，跑完保留
        f.write(f"RUNNER_TOOL_CACHE={CACHE}/toolcache\nXDG_CACHE_HOME={CACHE}/xdg\n"
                f"npm_config_cache={CACHE}/npm\nnpm_config_store_dir={CACHE}/pnpm-store\n"
                f"HOME={BASE}/home\nLANG=C.UTF-8\n")
        f.write("".join(f"{k}={v}\n" for k, v in S["runner_env"].items()))   # 默认没有，主服务器 .env 不变
    shutil.rmtree(DIST, ignore_errors=True); os.rename(tmp, DIST)
    subprocess.run(["chown", "-R", "ci:ci", DIST])

def tidy():
    """数据盘空间里用了超过 80% 就清缓存。"""
    st = os.statvfs(BASE)
    used = 1 - st.f_bavail / st.f_blocks
    if used > 0.8:
        log(f"空间已用 {used:.0%}，清缓存")
        shutil.rmtree(CACHE, ignore_errors=True)
        os.makedirs(CACHE); subprocess.run(["chown", "ci:ci", CACHE])

def jitconfig(repo, name, labels):
    """注册一次性编译机。409 = 同名编译机还在（上次注册的残留，2026-12-03 教训）：删掉同名的离线残留再试一次。"""
    body = {"name": name, "runner_group_id": 1, "labels": labels, "work_folder": "_work"}
    path = f"/repos/{OWNER}/{repo}/actions/runners"
    try:
        return api("POST", f"{path}/generate-jitconfig", body)["encoded_jit_config"]
    except urllib.error.HTTPError as e:
        if e.code != 409: raise
        stale = [r for r in api("GET", f"{path}?per_page=100")["runners"] if r["name"] == name and r["status"] != "online"]
        if not stale: raise
        for r in stale: api("DELETE", f"{path}/{r['id']}")
        log("409：删掉同名离线残留后重注册", repo, name)
        return api("POST", f"{path}/generate-jitconfig", body)["encoded_jit_config"]

PENDING_WARN = 600   # 任务排队超过 10 分钟写提醒（2026-12-03 教训：PR 任务 pending 16 分钟没人知道）
_pending_warned = set()
def warn_pending(alljobs):
    for _, repo, jid, _ in alljobs:
        info = JOBINFO.get(jid, {})
        if info.get("age", 0) > PENDING_WARN and jid not in _pending_warned:
            _pending_warned.add(jid)
            pr = f" PR #{info['pr']}" if info.get("pr") else ""
            alert(f"{repo}{pr} 任务 {jid} 已排队 {int(info['age'] // 60)} 分钟（先跑 python3 bin/machines-idle.py，云电脑等别处空着就改派或并行先跑，见 docs/machine-pick.md、CI.md）")

def run_one(repo, job_id, light):
    base = ["self-hosted", "linux", "x64" if ARCH == "x64" else "ARM64"]
    if isinstance(light, tuple):   # 改派：带上任务要的全部标签（含开发机标签）
        labels = base + [l for l in light[1] if l.lower() not in [b.lower() for b in base]]
    else:
        labels = base + ([PICK] if light == PICK else [LABEL] + (["light"] if light else []))
    cfg = jitconfig(repo, f"{S['name_prefix']}-{repo}-{job_id}", labels)
    d = f"{JOBS}/{job_id}"
    shutil.rmtree(d, ignore_errors=True)
    subprocess.run(["cp", "-a", DIST, d], check=True)
    log("开跑", repo, job_id, "改派" if isinstance(light, tuple) else "选" if light == PICK else "轻" if light else "重")
    if isinstance(light, tuple) and light[0] == "dev": alert(f"{repo} 任务 {job_id} 已改派服务器（开发机离线）")   # A1 改派只在状态变化时提醒一次
    p = subprocess.Popen(["runuser", "-u", "ci", "--", f"{d}/run.sh", "--jitconfig", cfg], cwd=d)
    RP.add(job_id, repo, f"{S['name_prefix']}-{repo}-{job_id}", p, d)   # GitHub 已结束本机还在跑就收尾（reap.py）
    try:
        p.wait(timeout=3 * 3600)
    except subprocess.TimeoutExpired:
        log("超时 3 小时，结束", repo, job_id); reap.kill_tree(p, d)
    finally:
        RP.drop(job_id)
        shutil.rmtree(d, ignore_errors=True)
        log("结束并清理", repo, job_id)

def dev_runner_state():
    """各仓库常驻开发机编译机在不在线、忙不忙；查不到时 online 记 False 并标 unknown（不算离线计时，免得接口出错就改派）。"""
    out = {}
    for repo in DEV_RUNNERS:
        label = dev_label(repo)
        try:
            rs = api("GET", f"/repos/{OWNER}/{repo}/actions/runners?per_page=100")["runners"]
            mine = [r for r in rs if label in [l["name"] for l in r["labels"]]]
            out[repo] = {"online": any(r["status"] == "online" for r in mine),
                         "busy": all(r["busy"] for r in mine if r["status"] == "online") if mine else False}
        except Exception as e:
            log("查常驻编译机失败", repo, repr(e))
            out[repo] = {"online": False, "busy": False, "unknown": True}
    return out

def write_status(alljobs, devs):
    with lock:
        heavy_running = sum(1 for v in running.values() if is_heavy(v))
    heavy_waiting = sum(1 for _, _, jid, l in alljobs if is_heavy(l) and jid not in running)
    st = {"at": int(time.time()), "heavy_running": heavy_running, "heavy_waiting": heavy_waiting,
          "dev_runner": next(iter(devs.values()), {}), "dev_runners": devs,
          "dev_offline": sorted(r for r in devs if watch.offline(r))}
    tmp = STATUS + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f)
    os.chmod(tmp, 0o644)
    os.replace(tmp, STATUS)

RP = reap.Reaper(lambda *a: api(*a), OWNER, lambda *a: log(*a))
ov_busy = set()       # 正在做溢出检查的仓库
running = {}          # job_id -> 是否轻任务
lock = threading.Lock()

BR = bridgerun.BridgeRunners(CFG if PRIMARY else {}, lambda *a: jitconfig(*a), lambda *a: log(*a))
_br_busy = threading.Lock()
def bridge_step():
    """只有桥的 Windows 机器：过 80% 门槛才发任务。经桥要几秒，放后台线程，上一轮没做完就跳过。"""
    if not BR.machines or not _br_busy.acquire(blocking=False): return
    q = list(WIN_QUEUED)
    def go():
        try: BR.step(q, [j for _, _, j, _ in q])
        except Exception as e: log("桥编译机出错", repr(e))
        finally: _br_busy.release()
    threading.Thread(target=go, daemon=True).start()

def worker(repo, job_id, light):
    try:
        run_one(repo, job_id, light)
    except Exception as e:
        log("任务出错", repo, job_id, repr(e))
    finally:
        with lock:
            running.pop(job_id, None)

def overflow_step(ov, alljobs):
    """服务器这一轮没接走的任务，按仓库交给溢出层判断；再看公开中的仓库能不能转回。"""
    with lock: started = set(running)
    left = {}
    for repo, jid in [(r, j) for _, r, j, _ in alljobs] + DEV_QUEUED:
        if jid not in started and jid in JOBINFO: left.setdefault(repo, []).append(JOBINFO[jid])
    def one(repo, w):   # 转公开前要克隆全部历史检查，可能几分钟，放后台不挡派任务
        try: ov.consider(repo, w)
        except Exception as e: log("溢出出错", repo, repr(e))
        finally:
            with lock: ov_busy.discard(repo)
    for repo, w in left.items():
        with lock:
            if repo in ov_busy: continue
            ov_busy.add(repo)
        threading.Thread(target=one, args=(repo, w), daemon=True).start()
    try: ov.tick()
    except Exception as e: log("溢出转回出错", repr(e))
    JOBINFO.clear(); DEV_QUEUED.clear(); QUEUED_RUNS.clear(); PEER_RUNS.clear()

def main():
    ov = overflow.Overflow(api, OWNER, alert, CFG, f"{BASE}/overflow", TOKEN_FILE)
    sk = stuck.Stuck(api, OWNER, alert, f"{BASE}/stuck.json")
    log("启动", LABEL, S["role"], ARCH, f"重任务 {MAX_HEAVY} / 共 {MAX_TOTAL}")
    # 启动时没有任务在跑：清掉上次被中断（重启、被杀）留下的任务目录
    shutil.rmtree(JOBS, ignore_errors=True)
    os.makedirs(JOBS, exist_ok=True)
    subprocess.run(["chown", "ci:ci", JOBS])
    while True:
        try:
            with lock:
                idle = not running
            check_devnull()
            try: RP.step()   # 先收尾 GitHub 已结束的本地编译机，名额这一轮就能用
            except Exception as e: log("收尾出错", repr(e))
            if idle:          # 有任务在跑时不更新程序、不清缓存
                ensure_dist(); tidy()
            # 2026-12-01 改：所有仓库的等待任务合在一起按排队先后派，避免排前面的仓库一直占着重任务名额把别的仓库饿死
            devs = dev_runner_state()
            watch.update(devs)
            alljobs = []
            for repo in [r for r in private_repos() if r not in ov.public()]:   # 临时公开的仓库不派自建编译机
                alljobs += waiting_jobs(repo)
            if A1:   # 这轮的判断下一轮才用（同开发机）
                try: a1watch.update({A1: a1_state(lambda r: api("GET", f"/repos/{OWNER}/{r}/actions/runners?per_page=100")["runners"], private_repos())})
                except Exception as e: log("查 A1 状态失败", repr(e))
                A1_JOBS.clear()
            alljobs.sort()
            heavy_waiting_repos = {r for _, r, _, l in alljobs if is_heavy(l)}
            started_heavy = False   # 按容量派：一轮最多新开一个重任务，等它吃上内存下一轮再看余量
            for _, repo, jid, light in alljobs:
                with lock:
                    if jid in running or len(running) >= MAX_TOTAL:
                        continue
                    heavy_now = sum(1 for v in running.values() if is_heavy(v))
                    if is_heavy(light) and heavy_now >= MAX_HEAVY:
                        continue
                    if is_heavy(light) and S["mem_per_heavy_gb"] and heavy_now and (started_heavy or not room_for_heavy()):
                        continue   # 已在跑重任务时才看余量：一个都没跑时总能开一个，不会饿死
                    if is_heavy(light): started_heavy = True
                    # 轻编译机也能接重任务；同仓库还有重任务在排队时先不开轻编译机，免得它把重任务接走
                    if light is True and repo in heavy_waiting_repos:
                        continue
                    running[jid] = light
                threading.Thread(target=worker, args=(repo, jid, light), daemon=True).start()
            # 2026-12-05 改：提醒和卡住检查放在 overflow_step 前面，它会清空 JOBINFO（原来 warn_pending 在后面，读到的是空表，从没提醒过）
            bridge_step(); WIN_QUEUED.clear()
            warn_pending(alljobs)
            if PRIMARY:   # 卡住检查、溢出只由主服务器做（secondary 不碰别人的运行）
                try:
                    sk.check(QUEUED_RUNS, {i["run"] for i in JOBINFO.values()} | PEER_RUNS)
                except Exception as e:
                    log("卡住检查出错", repr(e))
                overflow_step(ov, alljobs)
            else:
                JOBINFO.clear(); DEV_QUEUED.clear(); QUEUED_RUNS.clear(); PEER_RUNS.clear()
            try:
                write_status(alljobs, devs)
            except Exception as e:
                log("写排队状态失败", repr(e))
        except urllib.error.HTTPError as e:
            log("GitHub 接口错误", e.code, e.reason)
        except Exception as e:
            log("出错", repr(e))
        time.sleep(POLL)

if __name__ == "__main__":
    main()
