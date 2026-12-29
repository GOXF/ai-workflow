"""A1 调度器的「读 LLY 排队快照」与「本机 gate 准入」（2026-12-29 Hark sched2）。
依据：用户 15:25 北京批第 2 条（A1 不再自己轮询 GitHub，改读 LLY 快照，治 403）；15:31 北京 A（调度器只按 gate 名额派单）。
- fetch()：POST <snapshot_url>（LLY 领单口 /v1/queue），带快照钥匙（文件 600，只在内存里用），顺带交本机 gate 状态；
  回来的快照超过 STALE 秒或取不到返回 None，调用方退回自己轮询（低频）。
- gate()：读 gate.py 写的 /run/goxf-gate/state.json，超过 60 秒算没有（退回老门槛）。"""
import json, os, time, urllib.request

STALE = 180


def gate(path="/run/goxf-gate/state.json"):
    try:
        with open(path) as f: g = json.load(f)
        return g if time.time() - g.get("at", 0) < 60 else None
    except (OSError, ValueError): return None


def allows(g, heavy, started_now=0):
    """gate 允许再开一个吗：OK 且该画像名额 > 本轮已开数。g 为 None 返回 None（调用方按老门槛）。"""
    if g is None: return None
    if g.get("state") != "OK": return False
    f = g.get("free") or {}
    return int(f.get("heavy" if heavy else "light", 0)) > started_now


def fetch(url, key_file, name, g):
    try:
        with open(key_file) as f: key = f.read().strip()
        body = json.dumps({"name": name, "gate": g or {}}).encode()
        req = urllib.request.Request(url, body, method="POST", headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r: d = json.loads(r.read())
        snap = d.get("snap") or {}
        return snap if d.get("ok") and time.time() - snap.get("at", 0) <= STALE else None
    except Exception:
        return None
