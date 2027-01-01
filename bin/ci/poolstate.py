"""领单口用的排队快照（2026-12-29 加，依据：用户 2026-12-29 13:58 北京批 runner 调度方案 Q1–Q11，方案 Q7「LLY 领单口」）。
dispatch.py（primary）每轮看任务时顺手记下：排队中的自托管任务、在跑任务是哪台编译机跑的、桥机器最近一次门槛探测；
本轮结束 flush() 写 /data/ci/queue.json（600，不含令牌），领单口 claimsvc.py 只读它，不自己轮询 GitHub（省接口次数，见 403 报告）。
finished()：上一轮还在排队/在跑、这一轮不见了的运行（多半刚结束），给 redispatch.py 查是不是掉线失败。"""
import json, os, time
import caps


class PoolState:
    def __init__(self, path):
        self.path = path
        self.queued, self.running = {}, {}
        self.runs_now, self.runs_prev, self._finished = {}, {}, []

    def seen_run(self, repo, run):
        self.runs_now[run["id"]] = repo

    def seen_job(self, repo, run, j):
        st, labels = j.get("status"), list(j.get("labels") or [])
        if st == "queued" and caps.self_hosted(labels):
            self.queued[j["id"]] = {"repo": repo, "job_id": j["id"], "run_id": run["id"], "name": j.get("name") or "",
                                    "labels": labels, "created_at": j.get("created_at") or "", "event": run.get("event")}
        elif st == "in_progress":
            self.running[j["id"]] = {"repo": repo, "job_id": j["id"], "runner": j.get("runner_name") or "", "labels": labels, "name": j.get("name") or ""}

    def flush(self, bridges=None):
        """本轮看完：算刚结束的运行，写快照，清空本轮记录。"""
        self._finished = [(repo, rid) for rid, repo in self.runs_prev.items() if rid not in self.runs_now]
        self.runs_prev, self.runs_now = self.runs_now, {}
        snap = {"at": int(time.time()), "queued": sorted(self.queued.values(), key=lambda q: q["created_at"]),
                "running": list(self.running.values()), "bridges": bridges or {}}
        tmp = self.path + ".tmp"
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f: json.dump(snap, f)
        os.replace(tmp, self.path)
        self.queued, self.running = {}, {}
        return snap

    def finished(self):
        return self._finished


if __name__ == "__main__":   # 自检
    import tempfile
    p = PoolState(os.path.join(tempfile.mkdtemp(), "q.json"))
    p.seen_run("r", {"id": 1}); p.seen_job("r", {"id": 1, "event": "push"}, {"id": 9, "status": "queued", "labels": ["self-hosted", "linux"], "created_at": "2026-12-29T00:00:00Z"})
    p.seen_job("r", {"id": 1}, {"id": 8, "status": "in_progress", "labels": ["self-hosted"], "runner_name": "a1-r-8"})
    s = p.flush(); assert len(s["queued"]) == 1 and s["running"][0]["runner"] == "a1-r-8" and p.finished() == []
    p.flush(); assert p.finished() == [("r", 1)]
    print("poolstate ok")
