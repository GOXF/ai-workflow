#!/usr/bin/env python3
"""服务器编译机调度：每分钟看 GOXF 所有私有仓库，有等本机标签（主服务器 goxf-server，东京 A1 goxf-a1，见 settings.py）编译机的任务，就临时注册一次性编译机去跑，跑完自动注销、删工作目录。
令牌读 /root/keys/github-pat.txt（只在内存里用）；任务以 ci 用户运行，读不到 /root。重任务一次只跑一个。
开发机改派（2026-12-02，计划见仓库 docs/plans/scheduler.md）：项目登记的开发机编译机连续离线超过 10 分钟，
服务器临时起一次性编译机、带上开发机的标签把排给它的任务接走；标了 windows 的任务接不了，只提醒。
仓库 -> 开发机的对应放服务器私密配置 /data/ci/config.json：
{"dev_runners": {"<仓库>": {"label": "<标签>", "reassign": true}}}。reassign 只在项目确认任务在 Linux 也能跑后才写 true
（例如 Windows 专属步骤都有 if: runner.os == 'Windows'）；写成字符串 "<标签>" 等于只看在线、不改派。
提醒写 /root/ops/ALERTS.md（不弹窗，Hark 教训检查发现非空即处理时带给用户）。"""
import json, os, shutil, subprocess, sys, threading, time, urllib.request, urllib.error, tarfile, calendar
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import overflow, stuck, settings, spare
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
OFFLINE_AFTER = 600   # 开发机离线超过这么多秒才改派
def load_config():
    try:
        with open(CONFIG) as f: return json.load(f)
    except FileNotFoundError: return {}
CFG = load_config()
DEV_RUNNERS = CFG.get("dev_runners", {}) if PRIMARY else {}   # 仓库 -> 它自有常驻编译机（开发机），可带备用机 "spare"（见 spare.py）
def dev_label(repo):
    v = DEV_RUNNERS.get(repo); return v.get("label") if isinstance(v, dict) else v
def dev_reassign(repo):
    v = DEV_RUNNERS.get(repo); return isinstance(v, dict) and v.get("reassign") is True
MAX_TOTAL = S["max_total"]   # 同时最多几个任务（主服务器 3）
MAX_HEAVY = S["max_heavy"]   # 吃内存的任务（没标 light 的）一次最多几个（主服务器 1）
log = lambda *a: print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)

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
    """记各开发机从什么时候开始离线；离线超过 OFFLINE_AFTER 才算「要改派」，状态变化时提醒一次。"""
    def __init__(self, now=time.time): self.since, self.now, self.warned = {}, now, set()
    def update(self, states):
        for repo, st in states.items():
            if st.get("unknown"): continue
            if st.get("online"):
                if repo in self.since and self.since[repo] is None:
                    alert(f"{repo} 开发机编译机恢复在线，停止改派")
                self.since.pop(repo, None)
            else:
                first = repo not in self.since
                if first: self.since[repo] = self.now()
                elif self.since[repo] is not None and self.now() - self.since[repo] >= OFFLINE_AFTER:
                    alert(f"{repo} 开发机编译机离线超过 {OFFLINE_AFTER // 60} 分钟，" + ("Linux 任务改派服务器" if dev_reassign(repo) else "没登记改派，任务继续等"))
                    self.since[repo] = None   # None = 已确认离线
    def offline(self, repo): return repo in self.since and self.since[repo] is None

def classify(repo, job, watch):
    """排队中的一个任务该怎么派：返回 kind，或 None 表示服务器不接。"""
    labels = job["labels"]
    if PICK in labels: return PICK
    if LABEL in labels: return "light" in labels
    dev = dev_label(repo)
    if dev and dev in labels and dev_reassign(repo) and watch.offline(repo):
        if any(r["status"] == "online" for r in SPARES.get(repo, [])):
            return None   # 备用机在线：由它接（spare.py），服务器不起编译机，免得接错任务后空等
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
SPARE = spare.Spare(lambda *a, **k: api(*a, **k), OWNER, lambda *a: log(*a))
SPARES = {}   # 仓库 -> 本轮查到的备用编译机（GitHub 编译机列表里带备用标签的）
JOBINFO = {}   # job_id -> {"age", "event", "run", "pr"}：给溢出层用
DEV_QUEUED = []   # [(仓库, job_id)]：排给开发机、服务器不接的任务
QUEUED_RUNS = []  # [(仓库, run)]：本轮看到的排队中的运行，给 stuck 查卡住的
PEER_RUNS = set() # 有任务排给别台编译机的运行：stuck 不当它「看不见」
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
                kind = classify(repo, j, watch)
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
            alert(f"{repo}{pr} 任务 {jid} 已排队 {int(info['age'] // 60)} 分钟（别的编译机若空着，项目可改 runs-on 标签，见 CI.md）")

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
    if isinstance(light, tuple): alert(f"{repo} 任务 {job_id} 已改派服务器（开发机离线）")
    try:
        subprocess.run(["runuser", "-u", "ci", "--", f"{d}/run.sh", "--jitconfig", cfg], cwd=d, timeout=3 * 3600)
    except subprocess.TimeoutExpired:
        log("超时 3 小时，结束", repo, job_id)
    finally:
        shutil.rmtree(d, ignore_errors=True)
        log("结束并清理", repo, job_id)

def dev_runner_state():
    """各仓库常驻开发机编译机在不在线、忙不忙；查不到时 online 记 False 并标 unknown（不算离线计时，免得接口出错就改派）。"""
    out = {}
    for repo in DEV_RUNNERS:
        label = dev_label(repo)
        try:
            rs = api("GET", f"/repos/{OWNER}/{repo}/actions/runners?per_page=100")["runners"]
            mine, spares = spare.split_runners(rs, label, spare.spare_label(DEV_RUNNERS, repo))   # 备用机带上开发机标签时不算开发机
            out[repo] = {"online": any(r["status"] == "online" for r in mine),
                         "busy": all(r["busy"] for r in mine if r["status"] == "online") if mine else False}
            SPARES[repo] = spares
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
          "dev_offline": sorted(r for r in devs if watch.offline(r)), "spare": SPARE.state}
    tmp = STATUS + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f)
    os.chmod(tmp, 0o644)
    os.replace(tmp, STATUS)

ov_busy = set()       # 正在做溢出检查的仓库
running = {}          # job_id -> 是否轻任务
lock = threading.Lock()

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

def spare_step(devs):
    """开发机顶不上时让备用机接排给开发机的任务（spare.py）。备用机状态下一轮 classify 才用到。"""
    for repo in DEV_RUNNERS:
        label, sp = dev_label(repo), spare.spare_label(DEV_RUNNERS, repo)
        if not sp or repo not in SPARES or devs.get(repo, {}).get("unknown"): continue
        ages = [JOBINFO[j]["age"] for r, j in DEV_QUEUED if r == repo and j in JOBINFO]
        SPARE.step(repo, label, sp, SPARES[repo], devs[repo], ages)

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
            if idle:          # 有任务在跑时不更新程序、不清缓存
                ensure_dist(); tidy()
            # 2026-12-01 改：所有仓库的等待任务合在一起按排队先后派，避免排前面的仓库一直占着重任务名额把别的仓库饿死
            devs = dev_runner_state()
            watch.update(devs)
            alljobs = []
            for repo in [r for r in private_repos() if r not in ov.public()]:   # 临时公开的仓库不派自建编译机
                alljobs += waiting_jobs(repo)
            alljobs.sort()
            spare_step(devs)   # 要在 overflow_step 清空 JOBINFO 之前
            heavy_waiting_repos = {r for _, r, _, l in alljobs if is_heavy(l)}
            for _, repo, jid, light in alljobs:
                with lock:
                    if jid in running or len(running) >= MAX_TOTAL:
                        continue
                    heavy_now = sum(1 for v in running.values() if is_heavy(v))
                    if is_heavy(light) and heavy_now >= MAX_HEAVY:
                        continue
                    # 轻编译机也能接重任务；同仓库还有重任务在排队时先不开轻编译机，免得它把重任务接走
                    if light is True and repo in heavy_waiting_repos:
                        continue
                    running[jid] = light
                threading.Thread(target=worker, args=(repo, jid, light), daemon=True).start()
            # 2026-12-05 改：提醒和卡住检查放在 overflow_step 前面，它会清空 JOBINFO（原来 warn_pending 在后面，读到的是空表，从没提醒过）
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
