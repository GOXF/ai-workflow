"""领单口侧的「各机 gate 汇总」与 A1 排队快照接口（2026-12-29 Hark sched2，依据：用户 15:25 北京第 2 条「A1 改读 LLY 排队快照」、
15:31 北京 A「gate 算出的 free 填进 /capacity，调度器只按它派单」）。
- POST /v1/queue：A1 等不自己轮询 GitHub 的调度器凭「快照钥匙」（/root/keys/ci-claim/snapshot-<名>.key，600）来取 /data/ci/queue.json，
  同时把本机 gate 状态（gate.py 的 state.json）交上来，存 gates.json。
- gate_free(...)：capacity 用；某台的 gate 新鲜（≤ GATE_FRESH 秒）就用 gate 的名额，旧了按 0 算（宁可不派）。"""
import hashlib, hmac, json, os, time

KEY_DIR = "/root/keys/ci-claim"
GATE_FRESH = 120


def key_name(header):
    """Authorization: Bearer <钥匙> → 钥匙对应的机器名；不对返回 None。钥匙只比哈希。"""
    tok = (header or "").removeprefix("Bearer ").strip()
    if len(tok) < 32: return None
    th = hashlib.sha256(tok.encode()).hexdigest()
    try: names = [f[len("snapshot-"):-4] for f in os.listdir(KEY_DIR) if f.startswith("snapshot-") and f.endswith(".key")]
    except OSError: return None
    for n in names:
        try:
            with open(os.path.join(KEY_DIR, f"snapshot-{n}.key")) as f: k = f.read().strip()
        except OSError: continue
        if hmac.compare_digest(hashlib.sha256(k.encode()).hexdigest(), th): return n
    return None


def queue(header, body, jload, jsave, lock, queue_path, log):
    name = key_name(header)
    if not name: return 401, {"ok": False, "reason": "bad_key"}
    g = body.get("gate")
    if isinstance(g, dict):
        with lock:
            gates = jload("gates.json"); gates[name] = dict(g, got=int(time.time())); jsave("gates.json", gates)
    snap = jload(queue_path)
    return 200, {"ok": True, "snap": {"at": snap.get("at", 0), "queued": snap.get("queued", []), "running": snap.get("running", [])}}


def free_of(g, light, now):
    """gate 状态 → 名额；不新鲜或不是 OK 都是 0。"""
    if not isinstance(g, dict) or now - g.get("got", g.get("at", 0)) > GATE_FRESH: return None
    if g.get("state") != "OK": return 0
    f = g.get("free") or {}
    return int(f.get("light" if light else "heavy", 0) if light or "heavy" in f else f.get("medium", 0))


def bridge_free(b, now):
    """桥机器门槛探测里带的 Windows gate（GSTATE 0=OK 1=HOLD 2=BLOCK，GFREE 名额，GAGE 秒）。没有 gate 返回 None（按老门槛）。"""
    if "GSTATE" not in b or b.get("GAGE", 999) > 90 or now - b.get("at", 0) > 900: return None
    return int(b.get("GFREE", 0)) if int(b["GSTATE"]) == 0 else 0
