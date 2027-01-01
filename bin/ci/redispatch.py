"""掉线片自动重派（2026-12-29 加，依据：用户 2026-12-29 13:58 北京批 runner 调度方案 Q1–Q11，方案 §5.3）。
dispatch.py（primary）每轮把「上一轮还在、这一轮不见了」的运行交给 step()：查它的结论，失败/取消的再看各任务的注解，
是编译机掉线才算掉线：本令牌没有 Checks 读权限（读注解 403），所以按步骤判断——
任务失败、没有任何一步是 failure、但有步骤被 cancelled 或没跑完（编译机被关/失联时正在跑的那步就是这样）；能读注解时再用注解
（lost communication / shutdown signal）确认。只看运行结论为 failure 的（人手取消的运行结论是 cancelled，不重跑），调 rerun-failed-jobs 只重跑失败的片（成功的不重跑），
同一运行最多自动 2 次；第 2 次之后还掉线写提醒交给人看（可能是真 bug）。掉线的若是 bot 编译机（名字 bot-<名>-<仓库>-<任务号>），
记进 dropped.json，领单口 30 分钟内不再派给它。真失败（测试红）不重跑。"""
import json, os, time

LOST = ("lost communication with the server", "received a shutdown signal")
MAX_RERUN = 2
KEEP = 2 * 86400


def _load(path):
    try:
        with open(path) as f: return json.load(f)
    except (OSError, ValueError): return {}


def _save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f: json.dump(data, f)
    os.replace(tmp, path)


def bot_of(runner, repo, job_id):
    """bot-<名>-<仓库>-<任务号> -> <名>；不是 bot 编译机返回 None。"""
    tail = f"-{repo}-{job_id}"
    if not runner.startswith("bot-") or not runner.endswith(tail): return None
    return runner[4:-len(tail)] or None


def looks_lost(j):
    """步骤看起来是编译机中途没了：没有失败的步骤，但有被取消或没跑完的步骤。"""
    steps = j.get("steps") or []
    if any(s.get("conclusion") == "failure" for s in steps): return False
    return not steps or any(s.get("conclusion") == "cancelled" or s.get("status") != "completed" for s in steps)


class Redispatch:
    def __init__(self, api, owner, alert, log, state_file, dropped_file, now=time.time):
        self.api, self.owner, self.alert, self.log, self.now = api, owner, alert, log, now
        self.file, self.dropped_file = state_file, dropped_file
        self.state = _load(state_file)   # run_id(str) -> {"repo", "n", "at"}

    def lost_jobs(self, repo, rid):
        out = []
        for j in self.api("GET", f"/repos/{self.owner}/{repo}/actions/runs/{rid}/jobs?filter=latest&per_page=100")["jobs"]:
            if j.get("conclusion") not in ("failure", "cancelled") or not any(l.lower() == "self-hosted" for l in j.get("labels") or []):
                continue
            if looks_lost(j) and self.confirm(repo, j): out.append(j)
        return out

    def confirm(self, repo, j):
        """能读注解就用注解确认；没权限（403）或出错就信步骤判断。"""
        try: notes = self.api("GET", f"/repos/{self.owner}/{repo}/check-runs/{j['id']}/annotations") or []
        except Exception: return True
        return not notes or any(any(k in (n.get("message") or "") for k in LOST) for n in notes)

    def step(self, finished):
        now, changed = self.now(), False
        for repo, rid in finished:
            try:
                run = self.api("GET", f"/repos/{self.owner}/{repo}/actions/runs/{rid}")
                if run.get("status") != "completed" or run.get("conclusion") != "failure": continue
                lost = self.lost_jobs(repo, rid)
            except Exception as e:
                self.log("掉线检查失败，不动", repo, rid, repr(e)); continue
            if not lost: continue
            names = "、".join(j.get("name") or str(j["id"]) for j in lost)
            for j in lost: changed |= self.mark_dropped(repo, j)
            st = self.state.setdefault(str(rid), {"repo": repo, "n": 0, "at": now})
            if st["n"] >= MAX_RERUN:
                if st.get("gave_up"): continue
                st["gave_up"] = True; changed = True
                self.alert(f"{repo} 运行 {rid} 已自动重派 {MAX_RERUN} 次仍有片掉线（{names}），交给人看"); continue
            try:
                self.api("POST", f"/repos/{self.owner}/{repo}/actions/runs/{rid}/rerun-failed-jobs")
            except Exception as e:
                self.log("重派失败", repo, rid, repr(e)); continue
            st.update(n=st["n"] + 1, at=now); changed = True
            self.log("掉线重派", repo, rid, f"第 {st['n']} 次", names)
        for k, st in list(self.state.items()):
            if now - st["at"] > KEEP: del self.state[k]; changed = True
        if changed: _save(self.file, self.state)

    def mark_dropped(self, repo, j):
        bot = bot_of(j.get("runner_name") or "", repo, j["id"])
        if not bot: return False
        d = _load(self.dropped_file); d[bot] = int(self.now()); _save(self.dropped_file, d)
        self.log("bot 掉线，30 分钟内不派长片", bot)
        return True


if __name__ == "__main__":   # 自检：用假接口走一遍「掉线 → 重派 2 次 → 提醒」
    import tempfile
    d = tempfile.mkdtemp(); calls, alerts = [], []
    def api(m, p, *a):
        calls.append((m, p))
        if p.endswith("/runs/7"): return {"status": "completed", "conclusion": "failure"}
        if "/jobs" in p: return {"jobs": [{"id": 5, "name": "shard 2", "conclusion": "failure", "labels": ["self-hosted"], "runner_name": "bot-hk-a-r-5",
                                           "steps": [{"status": "completed", "conclusion": "success"}, {"status": "completed", "conclusion": "cancelled"}]},
                                          {"id": 6, "name": "shard 3", "conclusion": "failure", "labels": ["self-hosted"],
                                           "steps": [{"status": "completed", "conclusion": "failure"}]}]}
        if p.endswith("/5/annotations"): raise PermissionError("403")   # 没有 Checks 权限时信步骤
        if p.endswith("/6/annotations"): return [{"message": "Process completed with exit code 1."}]
        return None
    r = Redispatch(api, "O", alerts.append, lambda *a: None, f"{d}/s.json", f"{d}/drop.json")
    for _ in range(3): r.step([("r", 7)])
    assert sum(1 for c in calls if c[0] == "POST") == 2 and len(alerts) == 1, (calls, alerts)
    assert "hk-a" in _load(f"{d}/drop.json") and bot_of("a1-r-5", "r", 5) is None
    print("redispatch ok")
