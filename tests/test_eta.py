#!/usr/bin/env python3
"""开编即报时 bin/ci/eta.py 离线测试（不连 GitHub）。"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "ci"))
import eta

T0 = eta.ts("2026-12-03T08:00:00Z")   # 北京 16:00
def run(**k):
    r = {"id": 1, "name": "check", "status": "in_progress", "conclusion": None, "event": "pull_request",
         "created_at": "2026-12-03T08:00:00Z", "updated_at": "2026-12-03T08:09:00Z", "html_url": "u",
         "head_sha": "abcdef1234", "workflow_id": 7, "pull_requests": [{"number": 5}]}
    r.update(k); return r

l = eta.line(run(), T0 + 600, 5, T0 + 60)
assert "预计 **16:10（北京）** 编完" in l and "16:00 开始排队" in l and "中位数 10 分钟" in l, l
assert "已超出 5 分钟" in eta.line(run(), T0 + 600, 5, T0 + 900)
assert "算不出预计" in eta.line(run(), None, 0, T0)
l = eta.line(run(status="completed", conclusion="success"), T0 + 600, 5, T0 + 700)
assert l.startswith("- ✅ 通过 check：16:09（北京）编完，用时 9 分钟，原预计 16:10"), l
assert "❌ 失败" in eta.line(run(status="completed", conclusion="failure"), None, 0, T0)

# 只取每个 PR 最新提交、每个流程最新一次；push 触发的不算
rs = [run(id=1, head_sha="old", created_at="2026-12-03T07:00:00Z"),
      run(id=2), run(id=3, run_attempt=2), run(id=4, workflow_id=8, name="build"),
      run(id=5, event="push", pull_requests=[])]
out = eta.latest_per_pr(rs, lambda r: [p["number"] for p in r["pull_requests"]])
assert list(out) == [5], out
sha, lst = out[5]
assert sha == "abcdef1234" and [r["id"] for r in lst] == [4, 3], [r["id"] for r in lst]

b = eta.body("abcdef1234", ["- a"])
assert b.startswith(eta.MARK) and "`abcdef1`" in b
print("eta 离线测试通过")
