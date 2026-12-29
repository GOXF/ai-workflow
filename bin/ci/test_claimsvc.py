"""claimsvc 自检：假 GitHub 接口 + 临时目录。python3 test_claimsvc.py"""
import json, os, sys, tempfile, time
d = tempfile.mkdtemp(); os.environ["CLAIM_DIR"] = d; os.environ["CLAIM_QUEUE"] = f"{d}/queue.json"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import claimsvc as c
c.CODE_DIR = f"{d}/keys"; c.CONFIG = f"{d}/none.json"
calls = []
def api(m, p, body=None):
    calls.append((m, p, body))
    if "/actions/jobs/" in p: return {"status": "queued"}
    if p.endswith("generate-jitconfig"): return {"encoded_jit_config": "JIT"}
    if "releases/latest" in p: return {"tag_name": "v2.339.1"}
    return {"runners": []}
c.api = api
def ago(s): return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - s))
q = lambda jid, name, labels, age: {"repo": "feigebot", "job_id": jid, "run_id": 1, "name": name, "labels": labels, "created_at": ago(age)}
json.dump({"at": time.time(), "queued": [
    q(1, "plan", ["self-hosted", "ci-pick"], 300),
    q(2, "shard 1 (bot-ok)", ["self-hosted", "goxf-any", "linux"], 30),       # 太新，bot 要等 45 秒
    q(3, "build", ["self-hosted", "goxf-any", "linux", "rust"], 300),         # 没 bot-ok（多一个 rust，bot 编译机标签不含它，不会误接）
    q(4, "shard 2 (bot-ok)", ["self-hosted", "goxf-any", "linux"], 100),
    q(5, "lint", ["self-hosted", "goxf-any", "linux", "light"], 25),
    q(6, "win", ["self-hosted", "goxf-any", "windows"], 300)],
    "running": [{"runner": "a1-feigebot-9"}], "bridges": {"prod": {"ok": True, "max": 1, "at": time.time(), "RUNNERS": 0}}}, open(f"{d}/queue.json", "w"))
bot = open(c.mint("hk", uses=1)).read().strip()
wzj = open(c.mint("wzj", uses=-1, ttl="never", trusted=True, light_only=True)).read().strip()
spec = {"os": "linux", "arch": "arm64", "session_left_min": 60}
code, r = c.claim("Bearer " + bot, spec); assert r["ok"] and r["job_id"] == 4 and "tier-b" in r["labels"] and r["runner_name"] == "bot-hk-feigebot-4", r
assert "JIT" == r["jit_config"] and "linux-arm64" in r["runner_url"]
code, r = c.claim("Bearer " + bot, spec); assert code == 200 and r["reason"] == "code_used_up", r   # 一次性
code, r = c.claim("Bearer wrong", spec); assert code == 401
code, r = c.claim("Bearer " + wzj, dict(spec, arch="x64")); assert r.get("reason") == "no_job", r   # 同仓库有重任务（job 2）会被轻编译机误接
snap = json.load(open(f"{d}/queue.json")); snap["queued"] = [x for x in snap["queued"] if x["job_id"] in (5, 6)]; json.dump(snap, open(f"{d}/queue.json", "w"))
h = c.jload("heart.json"); h["wzj"]["claim_at"] = 0; c.jsave("heart.json", h)
code, r = c.claim("Bearer " + wzj, dict(spec, arch="x64")); assert r["ok"] and r["job_id"] == 5 and r["runner_name"] == "wzj-feigebot-5", r
code, r = c.claim("Bearer " + wzj, dict(spec, arch="x64")); assert code == 429                           # 太快
bot2 = open(c.mint("hk2", uses=3)).read().strip()
code, r = c.claim("Bearer " + bot2, dict(spec, session_left_min=5)); assert r["reason"] == "session_short"
json.dump({"hk2": int(time.time())}, open(f"{d}/dropped.json", "w"))
c.jload("heart.json"); h = c.jload("heart.json"); h["hk2"]["claim_at"] = 0; c.jsave("heart.json", h)
code, r = c.claim("Bearer " + bot2, spec); assert r["reason"] == "dropped_recently", r
cap = c.capacity(["linux"]); assert cap["by"]["a1"] == 2 and cap["by"]["bots"] == 2 and cap["free"] == 4 and cap["shards"] == 6, cap
cap = c.capacity(["linux"], light=True); assert cap["by"]["wzj"] == 1, cap
cap = c.capacity(["windows"]); assert cap["by"] == {"prod": 1}, cap
cap = c.capacity(["linux", "x64"]); assert "a1" not in cap["by"], cap
# winbash（2026-12-29）：need=any = 没写系统的任务，Linux 池 + 装了 bash 的 Windows 桥机器都算名额；没 bash 的生产机不算
_s = json.load(open(f"{d}/queue.json")); _bk = dict(_s)
_s["bridges"] = {"prod": {"ok": True, "max": 1, "at": time.time(), "RUNNERS": 0, "caps": ["windows", "x64"]},
                 "dev": {"ok": True, "max": 1, "at": time.time(), "RUNNERS": 0, "GSTATE": 0, "GFREE": 1, "GAGE": 5, "caps": ["bash", "douyin-dev", "windows", "x64"]}}
json.dump(_s, open(f"{d}/queue.json", "w"))
cap = c.capacity(["any"]); assert cap["by"]["dev"] == 1 and "prod" not in cap["by"] and cap["by"]["a1"] == 2 and "bots" in cap["by"], cap
cap = c.capacity(["linux"]); assert "dev" not in cap["by"] and "prod" not in cap["by"], cap          # 写了 linux：照旧不算 Windows
cap = c.capacity(["windows"]); assert cap["by"] == {"prod": 1, "dev": 1}, cap                            # 写了 windows：照旧
_s["bridges"]["dev"]["GSTATE"] = 2; json.dump(_s, open(f"{d}/queue.json", "w"))
cap = c.capacity(["any"]); assert cap["by"]["dev"] == 0, cap                                             # 开发机 gate BLOCK（用户在用）：0
_s["bridges"]["dev"].pop("caps"); json.dump(_s, open(f"{d}/queue.json", "w"))
cap = c.capacity(["any"]); assert "dev" not in cap["by"], cap                                            # 老快照没 caps：保守不算
json.dump(_bk, open(f"{d}/queue.json", "w"))
assert not any("token" in json.dumps(x) for x in calls)
print("claimsvc ok")
# 安全：同仓库有标签相容的非 bot-ok 排队 job 时不发给 bot
json.dump({"at": time.time(), "queued": [q(10, "shard (bot-ok)", ["self-hosted", "goxf-any", "linux"], 100),
                                         q(11, "build", ["self-hosted", "goxf-any", "linux"], 100)], "running": [], "bridges": {}}, open(f"{d}/queue.json", "w"))
bot3 = open(c.mint("hk3", uses=2)).read().strip()
code, r = c.claim("Bearer " + bot3, spec); assert r.get("reason") == "no_job", r
# /status
code, r = c.status("Bearer " + bot3, {"repo": "GOXF/feigebot", "sha": "a" * 40, "context": "ci-local/hk3", "state": "success"}); assert r["ok"]
code, r = c.status("Bearer " + bot3, {"repo": "feigebot", "sha": "a" * 40, "context": "ci/x", "state": "success"}); assert code == 400
print("claimsvc safety ok")
# 同标签组：发出一单后同组下一个 bot 拿第二个；编译机开跑后名额释放
json.dump({"at": time.time(), "queued": [q(20, "s1 (bot-ok)", ["self-hosted", "linux"], 100), q(21, "s2 (bot-ok)", ["self-hosted", "linux"], 100)], "running": [], "bridges": {}}, open(f"{d}/queue.json", "w"))
ba, bb, bc = (open(c.mint(n, uses=2)).read().strip() for n in ("ga", "gb", "gc"))
_, r1 = c.claim("Bearer " + ba, spec); _, r2 = c.claim("Bearer " + bb, spec); _, r3 = c.claim("Bearer " + bc, spec)
assert r1["job_id"] == 20 and r2["job_id"] == 21 and r3["reason"] == "no_job", (r1, r2, r3)
snap = json.load(open(f"{d}/queue.json")); snap["running"] = [{"runner": r1["runner_name"]}]; json.dump(snap, open(f"{d}/queue.json", "w"))
h = c.jload("heart.json"); h["gc"]["claim_at"] = 0; c.jsave("heart.json", h)
_, r3 = c.claim("Bearer " + bc, spec); assert r3.get("ok"), r3
print("claimsvc group ok")
# 对账：被别人接走 -> 删编译机；领 A 跑 B 非 bot-ok -> 提醒
c.ALERTS = f"{d}/alerts.md"; dels = []
c.unregister = lambda repo, name: dels.append(name)
v = {"bot": "wzj", "repo": "w", "at": time.time() - 30, "runner": "wzj-w-1", "trusted": True}
assert c.reconcile_one("1", v, {}, time.time(), lambda m, p: {"status": "in_progress", "runner_name": "a1-w-1"}) and dels == ["wzj-w-1"]
assert not c.reconcile_one("1", dict(v, at=time.time() - 5), {}, time.time())
vb = {"bot": "hk", "repo": "w", "at": time.time() - 30, "runner": "bot-hk-w-1", "trusted": False}
assert c.reconcile_one("1", vb, {"bot-hk-w-1": {"job_id": 2, "repo": "w", "name": "build"}}, time.time())
assert "非 bot-ok" in open(f"{d}/alerts.md").read()
print("claimsvc reconcile ok")
