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

# 按容量（2026-12-13）：max_heavy auto + mem_per_heavy
import pick as _p
m = {"name": "s", "kind": "server", "max_heavy": "auto", "mem_per_heavy": 1.5, "mem_reserve": 1}
assert _p.judge(m, {"ONLINE": 1, "CORES": 8, "LOAD": 1.4, "MEM": 4, "BUSY": 1}, {})[0] is True
assert _p.judge(m, {"ONLINE": 1, "CORES": 8, "LOAD": 1.4, "MEM": 2, "BUSY": 1}, {}) == (False, "内存不够")
assert _p.judge(m, {"ONLINE": 1, "CORES": 8, "LOAD": 1.4, "MEM": 9, "BUSY": 7}, {}) == (False, "有重任务在跑")
print("test_machines_idle 按容量 通过")

# 桥探测（2026-12-13）：没 key_file 算连不上；模拟桥返回探测输出
import tempfile as _t
assert _p.probe({"name": "w", "os": "windows", "connect": "mcp-bridge"}) == {"ONLINE": 0}
kf = _t.mktemp(); open(kf, "w").write("k\n")
calls = []
def fake(url, body, sid, timeout):
    calls.append(url)
    if body.get("method") == "tools/call":
        return sid, {"result": {"content": [{"type": "text", "text": "CORES=12\nLOAD=1.5\nMEM=20\nDISK=900\nARCH=x86_64\nBUSY=0"}]}}
    return "s1", {}
r = _p.probe_bridge({"bridge_url": "https://b/mcp/", "key_file": kf}, post=fake)
assert r["ONLINE"] == 1 and r["CORES"] == 12 and r["MEM"] == 20 and calls[0] == "https://b/mcp/k", r
print("test_machines_idle 桥探测 通过")
