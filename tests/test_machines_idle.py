import importlib.util, os, sys
from datetime import datetime
spec = importlib.util.spec_from_file_location("mi", os.path.join(os.path.dirname(__file__), "..", "bin", "machines-idle.py"))
mi = importlib.util.module_from_spec(spec); spec.loader.exec_module(mi)

s = mi.parse("CORES=4\nLOAD=1.5\nMEM=10\nDISK=40\nARCH=aarch64\nBUSY=0\n"); s["ONLINE"] = 1
assert s["CORES"] == 4 and s["LOAD"] == 1.5
assert mi.judge({"kind": "ci"}, s, {})[0]
assert mi.judge({"kind": "ci", "can_run": False}, s, {}) == (False, "规则禁止派活")
assert mi.judge({"kind": "ci"}, s, {"arch": "x86_64"}) == (False, "架构不对")
assert mi.judge({"kind": "ci"}, dict(s, LOAD=4), {}) == (False, "负载高")
assert mi.judge({"kind": "ci"}, dict(s, BUSY=1), {}) == (False, "有重任务在跑")
assert mi.judge({"kind": "ci", "max_heavy": 3}, dict(s, BUSY=1), {})[0]
assert mi.judge({"kind": "ci"}, s, {"mem": 16}) == (False, "内存不够")
assert mi.judge({"kind": "ci"}, {"ONLINE": 0}, {}) == (False, "连不上")
assert mi.judge({"kind": "github", "paid": True}, {"ONLINE": 1}, {})[1] == "要花钱，先问用户"
noon = datetime(2026, 12, 10, 10, 0, tzinfo=mi.BJ)
assert mi.in_quiet("09:00-12:00", noon) and not mi.in_quiet("22:00-06:00", noon)
assert mi.in_quiet("22:00-06:00", datetime(2026, 12, 10, 23, 0, tzinfo=mi.BJ))
rows = mi.rank([
    {"m": {"name": "prod", "kind": "prod"}, "s": s, "ok": True},
    {"m": {"name": "busy", "kind": "ci"}, "s": s, "ok": False},
    {"m": {"name": "a1", "kind": "ci"}, "s": s, "ok": True},
])
assert [r["m"]["name"] for r in rows] == ["a1", "prod", "busy"]
print("machines-idle ok")
