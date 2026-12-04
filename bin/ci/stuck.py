"""排队卡住的运行：调度看不见的 queued 运行，超 10 分钟提醒、超 15 分钟自动 cancel + rerun 一次（2026-12-05 加）。
依据：教训 2026-12-04 一个 PR 运行排队 10 分钟不开跑，actions/runs?status=queued 筛选查不到它（单查是 queued），
调度只用筛选找任务所以没派；手动 cancel + rerun 后 1 分钟内开跑。
只处理调度看不见的运行（它的任务没出现在等待列表里）：看得见、只是服务器忙在排队的不动，免得重跑把它排到队尾。
每个运行只自动重跑一次，做过的记在状态文件里（重启也不重做），重跑后还卡只提醒。"""
import calendar, json, os, time

ALERT_AFTER = 600    # 排队超过 10 分钟提醒
RERUN_AFTER = 900    # 超过 15 分钟 cancel + rerun 一次
KEEP = 7 * 86400     # 状态文件里的记录留 7 天
QUEUED = ("queued",)


def age(run, now):
    t = run.get("run_started_at") or run.get("created_at")
    return now - calendar.timegm(time.strptime(t, "%Y-%m-%dT%H:%M:%SZ")) if t else 0


class Stuck:
    def __init__(self, api, owner, alert, state_file, now=time.time):
        self.api, self.owner, self.alert, self.file, self.now = api, owner, alert, state_file, now
        self.alerted = set()
        try:
            with open(state_file) as f: self.state = {int(k): v for k, v in json.load(f).items()}
        except (FileNotFoundError, ValueError): self.state = {}

    def save(self):
        tmp = self.file + ".tmp"
        with open(tmp, "w") as f: json.dump(self.state, f)
        os.replace(tmp, self.file)

    def check(self, queued_runs, known_runs):
        """queued_runs：[(仓库, run)]，本轮看到的排队运行；known_runs：调度看得见（任务在等待列表里）的 run id。"""
        now, changed = self.now(), False
        for repo, run in queued_runs:
            rid, a = run["id"], age(run, now)
            if rid in known_runs or run.get("status") not in QUEUED: continue
            pr = (run.get("pull_requests") or [{}])[0].get("number")
            what = f"{repo}{f' PR #{pr}' if pr else ''} 运行 {rid}"
            st = self.state.get(rid)
            key = (rid, st and st["stage"])
            if a > ALERT_AFTER and key not in self.alerted:
                self.alerted.add(key)
                self.alert(f"{what} 已排队 {int(a // 60)} 分钟，调度看不见它的任务" + ("（已自动重跑过一次，不再重跑）" if st else ""))
            if a > RERUN_AFTER and st is None:
                self.api("POST", f"/repos/{self.owner}/{repo}/actions/runs/{rid}/cancel")
                self.state[rid] = {"repo": repo, "stage": "cancelled", "at": now}; changed = True
                self.alert(f"{what} 排队超过 {RERUN_AFTER // 60} 分钟，已自动取消，结束后重跑一次")
        for rid, st in list(self.state.items()):
            if st["stage"] == "cancelled":
                run = self.api("GET", f"/repos/{self.owner}/{st['repo']}/actions/runs/{rid}")
                if run.get("status") == "completed":
                    self.api("POST", f"/repos/{self.owner}/{st['repo']}/actions/runs/{rid}/rerun")
                    st.update(stage="rerun", at=now); changed = True
                    self.alert(f"{st['repo']} 运行 {rid} 已自动重跑")
            elif now - st["at"] > KEEP:
                del self.state[rid]; changed = True
        if changed: self.save()
