"""排队卡住的运行：调度看不见的 queued 运行，按「它该去的编译机」的实际状态判断是不是真卡住（2026-12-05 加，2026-12-29 改）。
依据：教训 2026-12-04 一个 PR 运行排队 10 分钟不开跑，actions/runs?status=queued 筛选查不到它（单查是 queued），
调度只用筛选找任务所以没派；手动 cancel + rerun 后 1 分钟内开跑。
只处理调度看不见的运行（它的任务没出现在等待列表里）：看得见、只是服务器忙在排队的不动，免得重跑把它排到队尾。
2026-12-29 改（用户原话「不能直接关，而是他需要有一个判断是否卡死或者出现错误的条件。之前直接卡时间不对」「要按这个改」）：
常驻编译机（仓库里登记的、不是调度临时注册的一次性编译机）不归调度管，它的任务调度永远「看不见」，
原来一律排队 15 分钟就 cancel + rerun，单台编译机排长队时几乎每条都被取消、重排到队尾（12-29 一个仓库一天 20 次）。
现在先看运行里排队的任务对应哪台常驻编译机（编译机标签 ⊇ 任务标签）：
  1. 有对应的编译机在线且在忙：正常排队，不动；排队超过 60 分钟提醒一次。
  2. 对应的编译机在线且空闲，任务连续 5 分钟没被接走：真卡住，cancel + rerun 一次。
  3. 对应的编译机都离线（含掉线但还标着忙，多半是编译机程序卡死，12-29 实例）：只提醒去看编译机（重跑也没人接）。
  4. 没有对应的常驻编译机（公共池、调度临时编译机接的任务）：照旧，超 10 分钟提醒、超 15 分钟 cancel + rerun 一次。
查任务或编译机出错时这一轮不动它（不按旧规则误取消）。
2026-12-31 改（用户 2026-12-31 18:24 北京「好」：修误取消，对已开跑或已被编译机领走的任务不取消/重派）：
运行列表里还标 queued、但它的任务已开跑（in_progress）或已被编译机领走（有 runner）时，原来 runner_state 只看 queued 任务、
找不到就返回 None，落进第 4 条「公共池」按运行开始时间算超 15 分钟直接取消（12-29 18:54 北京 一个仓库的运行
测速任务刚被常驻编译机接走即被取消、18:58 整条重跑）。现在：任务里有开跑/已领走的，或已没有在排队的任务，
本轮不动；真要取消前再查一次任务，已被领走就放弃取消。
每个运行只自动重跑一次，做过的记在状态文件里（重启也不重做），重跑后还卡只提醒。"""
import calendar, json, os, re, time

ALERT_AFTER = 600        # 公共池任务排队超过 10 分钟提醒
RERUN_AFTER = 900        # 公共池任务超过 15 分钟 cancel + rerun 一次
IDLE_STUCK_AFTER = 300   # 常驻编译机在线空闲、任务仍没被接走超过 5 分钟：算卡住
BUSY_ALERT_AFTER = 3600  # 常驻编译机忙、正常排队超过 60 分钟：提醒一次（不动）
KEEP = 7 * 86400         # 状态文件里的记录留 7 天
QUEUED = ("queued",)
WAITING = ("queued", "waiting", "pending", "requested")   # 还没开跑的任务状态


def claimed(jobs):
    """运行里有任务已开跑或已被编译机领走（排队中但带 runner），或已没有还没开跑的任务：都不该再取消整条运行。
    任务清单为空（查不到任务）不算，按原规则处理。"""
    if not jobs: return False
    if any(j.get("status") == "in_progress" or (j.get("status") in WAITING and (j.get("runner_id") or j.get("runner_name"))) for j in jobs):
        return True
    return not any(j.get("status") in WAITING for j in jobs)


def age(run, now):
    t = run.get("run_started_at") or run.get("created_at")
    return now - calendar.timegm(time.strptime(t, "%Y-%m-%dT%H:%M:%SZ")) if t else 0


def is_jit(repo, runner):
    """调度临时注册的一次性编译机：名字是 <前缀>-<仓库>-<任务号>（dispatch.py / bridgerun.py 的 jitconfig）。"""
    return bool(re.search(rf"-{re.escape(repo)}-\d+$", runner.get("name", "")))


def runner_state(repo, jobs, runners):
    """运行里排队任务对应的常驻编译机状态：busy / idle / offline；没有对应的常驻编译机返回 None（按公共池处理）。"""
    fixed = [r for r in runners if not is_jit(repo, r)]
    match = []
    for j in jobs:
        if j.get("status") not in QUEUED: continue
        want = set(j.get("labels") or [])
        match += [r for r in fixed if want and want <= {l["name"] for l in r.get("labels", [])}]
    if not match: return None
    online = [r for r in match if r.get("status") == "online"]
    if any(r.get("busy") for r in online): return "busy"
    if online: return "idle"
    return "offline"


class Stuck:
    def __init__(self, api, owner, alert, state_file, now=time.time):
        self.api, self.owner, self.alert, self.file, self.now = api, owner, alert, state_file, now
        self.alerted = set()
        self.idle_since = {}   # run id -> 第一次看到「对应编译机在线空闲、任务还在排队」的时间（只在内存，重启重新计）
        try:
            with open(state_file) as f: self.state = {int(k): v for k, v in json.load(f).items()}
        except (FileNotFoundError, ValueError): self.state = {}

    def save(self):
        tmp = self.file + ".tmp"
        with open(tmp, "w") as f: json.dump(self.state, f)
        os.replace(tmp, self.file)

    def once(self, key, msg):
        if key in self.alerted: return
        self.alerted.add(key); self.alert(msg)

    def jobs(self, repo, rid):
        return self.api("GET", f"/repos/{self.owner}/{repo}/actions/runs/{rid}/jobs?per_page=100").get("jobs", [])

    def cancel(self, repo, rid, what, why):
        try: taken = claimed(self.jobs(repo, rid))   # 取消前再查一次：刚被编译机领走的不取消（12-31）
        except Exception: return   # 查不到就这一轮不动
        if taken:
            self.idle_since.pop(rid, None)
            self.once((rid, "claimed"), f"{what} {why}，但任务刚被编译机领走/已开跑，不取消")
            return
        self.api("POST", f"/repos/{self.owner}/{repo}/actions/runs/{rid}/cancel")
        self.state[rid] = {"repo": repo, "stage": "cancelled", "at": self.now()}
        self.alert(f"{what} {why}，已自动取消，结束后重跑一次")

    def fixed_state(self, repo, rid, cache):
        """返回 (状态, 出错)；状态见 runner_state，另有 claimed（任务已开跑/已被领走，12-31）。编译机清单每轮每仓库只查一次。"""
        try:
            jobs = self.jobs(repo, rid)
            if claimed(jobs): return "claimed", False
            if repo not in cache:
                cache[repo] = self.api("GET", f"/repos/{self.owner}/{repo}/actions/runners?per_page=100").get("runners", [])
            if not cache[repo]: return None, False
            return runner_state(repo, jobs, cache[repo]), False
        except Exception:
            return None, True

    def check(self, queued_runs, known_runs):
        """queued_runs：[(仓库, run)]，本轮看到的排队运行；known_runs：调度看得见（任务在等待列表里）的 run id。"""
        now, before, cache, seen = self.now(), json.dumps(self.state, sort_keys=True), {}, set()
        for repo, run in queued_runs:
            rid, a = run["id"], age(run, now)
            if rid in known_runs or run.get("status") not in QUEUED: continue
            seen.add(rid)
            pr = (run.get("pull_requests") or [{}])[0].get("number")
            what = f"{repo}{f' PR #{pr}' if pr else ''} 运行 {rid}"
            st = self.state.get(rid)
            stage = st and st["stage"]
            if a <= ALERT_AFTER and rid not in self.idle_since: continue   # 10 分钟内不查，省接口
            fs, err = self.fixed_state(repo, rid, cache)
            if err: continue
            if fs != "idle": self.idle_since.pop(rid, None)
            if fs == "claimed": continue   # 已开跑/已被领走：不是卡住（12-31）
            if fs == "busy":
                if a > BUSY_ALERT_AFTER: self.once((rid, stage, "busy"), f"{what} 已排队 {int(a // 60)} 分钟，对应编译机一直在忙（正常排队，不取消）")
            elif fs == "offline":
                self.once((rid, stage, "offline"), f"{what} 已排队 {int(a // 60)} 分钟，对应编译机离线，重跑也没人接，请看编译机")
            elif fs == "idle":
                t0 = self.idle_since.setdefault(rid, now)
                if now - t0 > IDLE_STUCK_AFTER:
                    if st is None: self.cancel(repo, rid, what, f"对应编译机在线空闲 {int((now - t0) // 60)} 分钟仍没接走")
                    else: self.once((rid, stage, "idle"), f"{what} 对应编译机空闲却没接走（已自动重跑过一次，不再重跑）")
            else:   # 没有对应的常驻编译机：照旧
                self.once((rid, stage, "pool"), f"{what} 已排队 {int(a // 60)} 分钟，调度看不见它的任务" + ("（已自动重跑过一次，不再重跑）" if st else ""))
                if a > RERUN_AFTER and st is None: self.cancel(repo, rid, what, f"排队超过 {RERUN_AFTER // 60} 分钟")
        for rid in [r for r in self.idle_since if r not in seen]: del self.idle_since[rid]
        for rid, st in list(self.state.items()):
            if st["stage"] == "cancelled":
                run = self.api("GET", f"/repos/{self.owner}/{st['repo']}/actions/runs/{rid}")
                if run.get("status") == "completed":
                    self.api("POST", f"/repos/{self.owner}/{st['repo']}/actions/runs/{rid}/rerun")
                    st.update(stage="rerun", at=now)
                    self.alert(f"{st['repo']} 运行 {rid} 已自动重跑")
            elif now - st["at"] > KEEP:
                del self.state[rid]
        if json.dumps(self.state, sort_keys=True) != before: self.save()
