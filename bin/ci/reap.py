"""收尾已结束的本地编译机（2026-12-13 加，依据：教训 2026-12-13 GitHub 已把任务标 failure，本机 pytest 还跑了 8 分钟，
占着唯一重任务名额让别的 PR 排队 40 分钟；手动结束后 1 分钟内接上。用户 2026-12-13 13:17 北京「那就按建议来」）。
调度每轮调 step()：本机在跑的每个任务，每 INTERVAL 秒查一次它在 GitHub 上的状态；
已 completed、是本机这台编译机跑的、结束超过 GRACE 秒（给编译机自己正常退出留时间），就结束本地进程树，名额随之释放。
保守：查接口出错、任务是别的编译机跑的（一次性编译机可能接走同标签的另一个任务）、还没结束，一律不动。"""
import calendar, os, signal, time

INTERVAL = 120   # 每个任务多久查一次 GitHub
GRACE = 90       # GitHub 标结束后再等这么久，编译机还没自己退出才结束它
TERM_WAIT = 10   # SIGTERM 后等这么久，还在就 SIGKILL


def _ts(s):
    return calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M:%SZ")) if s else None


def _children():
    """{父 pid: [子 pid]}，读 /proc。"""
    out = {}
    for p in os.listdir("/proc"):
        if not p.isdigit(): continue
        try:
            with open(f"/proc/{p}/stat") as f: ppid = int(f.read().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError): continue
        out.setdefault(ppid, []).append(int(p))
    return out


def _in_dir(workdir):
    """当前目录或程序在任务目录里的进程（父进程已退、被收养到 1 号的也算）。"""
    hit, root = [], os.path.realpath(workdir) + os.sep
    for p in os.listdir("/proc"):
        if not p.isdigit(): continue
        for link in ("cwd", "exe"):
            try:
                if (os.path.realpath(os.readlink(f"/proc/{p}/{link}")) + os.sep).startswith(root):
                    hit.append(int(p)); break
            except OSError: pass
    return hit


def tree(pid, workdir=None, children=None, in_dir=None):
    """pid 和它全部后代，再加任务目录里的进程。"""
    kids = _children() if children is None else children
    seen, todo = set(), [pid]
    while todo:
        p = todo.pop()
        if p in seen: continue
        seen.add(p); todo += kids.get(p, [])
    if workdir: seen |= set((_in_dir if in_dir is None else in_dir)(workdir))
    seen.discard(os.getpid())
    return seen


def kill_tree(proc, workdir, sleep=time.sleep):
    """先 TERM 整棵树，等 TERM_WAIT 秒，还在的 KILL。返回结束的进程数。"""
    pids = tree(proc.pid, workdir)
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for p in sorted(pids):
            try: os.kill(p, sig)
            except (ProcessLookupError, PermissionError): pass
        if sig == signal.SIGTERM:
            sleep(TERM_WAIT)
            pids = {p for p in pids if os.path.exists(f"/proc/{p}")} | tree(proc.pid, workdir)
            if not pids: break
    return len(pids)


class Reaper:
    def __init__(self, api, owner, log, now=time.time, kill=kill_tree):
        self.api, self.owner, self.log, self.now, self.kill = api, owner, log, now, kill
        self.jobs = {}   # job_id -> {"repo", "runner", "proc", "dir", "checked", "reaped"}

    def add(self, job_id, repo, runner, proc, workdir):
        self.jobs[job_id] = {"repo": repo, "runner": runner, "proc": proc, "dir": workdir,
                             "checked": self.now(), "reaped": False}

    def drop(self, job_id):
        self.jobs.pop(job_id, None)

    def reaped(self, job_id):
        return self.jobs.get(job_id, {}).get("reaped", False)

    def step(self):
        now = self.now()
        for jid, j in list(self.jobs.items()):
            if j["reaped"] or now - j["checked"] < INTERVAL: continue
            if j["proc"].poll() is not None: continue   # 已自己退出，worker 会收尾
            j["checked"] = now
            try:
                st = self.api("GET", f"/repos/{self.owner}/{j['repo']}/actions/jobs/{jid}")
            except Exception as e:
                self.log("查任务状态失败，不动", j["repo"], jid, repr(e)); continue
            if st.get("status") != "completed" or st.get("runner_name") != j["runner"]: continue
            done = _ts(st.get("completed_at"))
            if done is not None and now - done < GRACE: continue
            j["reaped"] = True
            n = self.kill(j["proc"], j["dir"])
            self.log("收尾", j["repo"], jid, f"GitHub 已结束（{st.get('conclusion')}），本机还在跑，结束 {n} 个进程，释放名额")
