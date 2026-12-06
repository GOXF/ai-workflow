#!/usr/bin/env python3
"""「负责」行检查 bin/ci/owner.py 与 goxf-eta 盯 PR bin/ci/prwatch.py 离线测试（不连 GitHub）。样例取自 2026-12-06 各仓库实际 PR 正文（去掉了真实账号）。"""
import calendar, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "ci"))
import owner, prwatch

OK = [
    "负责：Hark/some.user9 · 预计 2026-12-06 14:20 北京",
    "- **负责**：Claude Code/a@b.com · 预计 2026-12-06 14:20（北京）",
    "负责：Hark/x_y.3b · 预计 P0 2026-12-06 14:20 北京（用户让 Hark 接手）",
    "负责：Codex/dev-1 · 预计 12-06 14:20 北京",
    "负责：待认领（认领时改成「<工具>/<账号> · 预计 <北京时间>」）",
    "负责：待项目接手（工作流体检发现，2026-12-01）",
]
BAD = {
    "": "没有",
    "负责：Hark": "只写了",
    "负责：Hark/GOXF · 预计 2026-12-06 14:30 北京": "组织名",
    "负责：ChatGPT dot / GOXF": "组织名",
    "负责：Hark 总控/fix-cookie-relay": "工具名",
    "负责：Hark/本账号（售后汇总方案 A）· 预计 2026-12-04 14:15 北京完成": "不像登录账号",
    "负责：Hark/飞鸽多店合并与AI接待（项目会话）": "不像登录账号",
    "负责：Hark/some.user9": "预计",
    "负责：Hark/some.user9 · 预计 14:30 北京": "预计",
    "负责：Hark/some.user9 · 预计 2026-12-06 14:30": "预计",
    "负责：Hark/GOXF · 已完成，等用户真机与合并": "组织名",
}
for b in OK:
    ok, msg, info = owner.check("标题\n" + b + "\n## 进度与交接")
    assert ok, (b, msg)
for b, want in BAD.items():
    ok, msg, _ = owner.check(b)
    assert not ok and want in msg, (b, msg)
ok, _, info = owner.check(OK[0])
assert info["eta"] == calendar.timegm((2026, 12, 6, 6, 20, 0)), info   # 北京 14:20 = UTC 06:20
assert owner.is_bot("dependabot[bot]") and owner.is_bot("x", "Bot") and not owner.is_bot("GOXF")

# 盯 PR
ts = lambda s: calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M:%SZ")) if s else None
T = calendar.timegm((2026, 12, 6, 6, 0, 0))   # 北京 14:00
def pr(body, draft=True, edited="2026-12-06T05:50:00Z", commit="2026-12-06T05:40:00Z", login="GOXF", typ="User", created="2026-12-06T04:00:00Z"):
    return {"number": 1, "isDraft": draft, "body": body, "url": "u", "createdAt": created,
            "lastEditedAt": edited, "author": {"login": login, "__typename": typ},
            "commits": {"nodes": [{"commit": {"committedDate": commit}}]}}
good = "负责：Hark/some.user9 · 预计 2026-12-06 14:30 北京"
assert prwatch.judge(pr(good), T, ts) is None                                    # 10 分钟前更新、没到预计
assert prwatch.judge(pr(good, draft=False, edited=None, commit="2026-12-06T01:00:00Z"), T, ts) is None   # 待审 PR 不盯超时
s, text, line = prwatch.judge(pr(good, edited="2026-12-06T05:00:00Z", commit="2026-12-06T04:30:00Z"), T, ts)   # 60 分钟没动静
assert s.startswith("stale:") and "超时无进度" in text and "60 分钟没动静" in line, (s, line)
s, text, line = prwatch.judge(pr("负责：Hark/some.user9 · 预计 2026-12-06 13:30 北京"), T, ts)   # 预计已过
assert s.startswith("late:") and "已过 30 分钟" in line, line
s2, _, _ = prwatch.judge(pr("负责：Hark/some.user9 · 预计 2026-12-06 13:30 北京", edited="2026-12-06T05:58:00Z"), T, ts)
assert s2 == s   # 只更新了正文、预计没改：同一状态，不重复写
assert prwatch.dur(3784 * 60) == "3 天" and prwatch.dur(5 * 3600) == "5 小时" and prwatch.dur(600) == "10 分钟"
assert prwatch.judge(pr("负责：待认领", edited="2026-12-06T01:00:00Z"), T, ts) is None   # 待认领不盯超时
s, text, line = prwatch.judge(pr("负责：Hark/GOXF"), T, ts)
assert s.startswith("owner:") and "负责行不合格" in text and line is None
assert prwatch.judge(pr("负责：Hark/GOXF", edited=None, commit="2026-12-05T01:00:00Z", created="2026-12-05T00:00:00Z"), T, ts)[1] is None   # 6 小时没动静的旧 PR 不写
assert prwatch.judge(pr("", login="dependabot", typ="Bot"), T, ts) is None

# step：同一状态只写一次，写超时同时记提醒
import tempfile
alerts = tempfile.mktemp()
prwatch.ALERTS = alerts
late = pr("负责：Hark/some.user9 · 预计 2026-12-06 13:30 北京")
data = {"data": {"repositoryOwner": {"repositories": {"nodes": [{"name": "r", "isArchived": False, "pullRequests": {"nodes": [late]}}]}}}}
posts = []
st = {}
for _ in range(2):
    prwatch.step(st, T, lambda q, v: data, lambda m, p, b: posts.append(p), lambda *a: None, "GOXF", ts)
assert posts == ["/repos/GOXF/r/issues/1/comments"], posts
assert open(alerts).read().count("超时无进度") == 1
late["body"] = "负责：Hark/some.user9 · 预计 2026-12-06 14:30 北京"   # 改了预计、刚更新 → 状态清掉
prwatch.step(st, T, lambda q, v: data, lambda m, p, b: posts.append(p), lambda *a: None, "GOXF", ts)
assert st["watch"] == {} and len(posts) == 1
os.remove(alerts)
print("负责行与盯 PR 离线测试通过")
