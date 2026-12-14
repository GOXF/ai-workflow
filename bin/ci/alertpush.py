#!/usr/bin/env python3
"""编译机提醒推手机（2026-12-14 加，依据：用户 2026-12-14 16:09 北京「我都是靠东京AMD那套来推送的，还是优先那边推送，然后再ntfy」）。

以前 dispatch.py、prwatch.py 只把提醒追加到 ALERTS.md，要等每小时的 Hark 教训检查带进对话，最多晚一小时。
现在由定时器每分钟跑一次本脚本：读 ALERTS.md 新增的整行 →
  1. 先走东京 AMD 统一推送（它自己按 微信 → ntfy → Server酱 → outbox 兜底）；
  2. AMD 连不上（SSH 失败、返回不认识的渠道）再直推本机 ntfy；
  3. 都失败就留着，下一分钟重推。
同一条提醒（去掉行首时间后相同）6 小时内只推一次；上次推送后 10 分钟内来的新提醒攒着，满 10 分钟合成一条推。
ALERTS.md 本身不动（Hark 教训检查照常带进对话、照常归档）；文件变短（被归档清空）就从头读。

私密值不进仓库，读 ALERTPUSH_ENV（默认 /root/keys/alertpush.env，KEY=VALUE 每行一个）：
  AMD=<用户@主机>  AMD_KEY=<私钥路径>  NTFY_ENV=<本机 ntfy 的 env，含 NTFY_TOPIC、NTFY_TOKEN>  NTFY_URL=<默认 http://127.0.0.1:2586>
环境变量：ALERTPUSH_ALERTS（默认 $AIW_OPS/ALERTS.md）、ALERTPUSH_STATE（默认 /var/lib/aiw/alertpush.json）、
ALERTPUSH_GAP（合并间隔秒，默认 600）、ALERTPUSH_DEDUP（去重秒，默认 21600）。
用法：alertpush.py [--dry]（--dry 只打印要推什么，不推、不改状态）。"""
import hashlib, json, os, re, shlex, subprocess, sys, time, urllib.parse, urllib.request

OPS = os.environ.get("AIW_OPS", "/root/ops")
ALERTS = os.environ.get("ALERTPUSH_ALERTS", os.path.join(OPS, "ALERTS.md"))
STATE = os.environ.get("ALERTPUSH_STATE", "/var/lib/aiw/alertpush.json")
ENVF = os.environ.get("ALERTPUSH_ENV", "/root/keys/alertpush.env")
GAP = int(os.environ.get("ALERTPUSH_GAP", "600"))
DEDUP = int(os.environ.get("ALERTPUSH_DEDUP", "21600"))
DRY = "--dry" in sys.argv
OK = ("wx", "ntfy", "sct", "outbox", "muted")   # AMD 返回这些都算已交给它（outbox/muted 是它自己的决定）


def kv(path):
    try: return dict(l.strip().split("=", 1) for l in open(path) if "=" in l and not l.startswith("#"))
    except OSError: return {}


def load():
    try: return json.load(open(STATE))
    except (OSError, ValueError): return {"offset": 0, "pending": [], "last_push": 0, "sent": {}}


def save(s):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    tmp = STATE + ".tmp"
    json.dump(s, open(tmp, "w"), ensure_ascii=False)
    os.replace(tmp, STATE)


def key(line):
    body = re.sub(r"^-\s*\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2})?\s*(北京)?\s*·?\s*", "", line.strip())
    return hashlib.sha1(body.encode()).hexdigest()[:16]


def amd(text, c):
    if not c.get("AMD") or not c.get("AMD_KEY"): return "noconf"
    py = 'import sys;sys.path.insert(0,"/home/ubuntu/notify");from notify import push;print(push(sys.stdin.read(),"ci"))'
    try:
        r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", "-i", c["AMD_KEY"], c["AMD"],
                            "python3 -c " + shlex.quote(py)], input=text, capture_output=True, text=True, timeout=90)
        out = (r.stdout.strip().splitlines() or [""])[-1]
        return out if r.returncode == 0 else "ssh%d" % r.returncode
    except Exception as e: return "err:" + str(e)[:60]


def ntfy(text, title, c):
    n = kv(c.get("NTFY_ENV", "/root/keys/ntfy.env"))
    if not n.get("NTFY_TOPIC"): return False
    qs = urllib.parse.urlencode({"title": title, "tags": "warning"})
    req = urllib.request.Request(c.get("NTFY_URL", "http://127.0.0.1:2586").rstrip("/") + "/" + n["NTFY_TOPIC"] + "?" + qs,
                                 data=text.encode(), method="POST",
                                 headers={"Authorization": "Bearer " + n["NTFY_TOKEN"]} if n.get("NTFY_TOKEN") else {})
    try:
        with urllib.request.urlopen(req, timeout=20) as x: return x.status == 200
    except Exception: return False


def main():
    s, now = load(), time.time()
    try: size = os.path.getsize(ALERTS)
    except OSError: size = 0
    if size < s["offset"]: s["offset"] = 0                 # 被归档清空，从头读
    if size > s["offset"]:
        with open(ALERTS, "rb") as f:
            f.seek(s["offset"]); chunk = f.read()
        end = chunk.rfind(b"\n") + 1                        # 只吃完整的行
        for line in chunk[:end].decode("utf-8", "replace").splitlines():
            if not line.strip(): continue
            k = key(line)
            if now - s["sent"].get(k, 0) < DEDUP or any(p["k"] == k for p in s["pending"]): continue
            s["pending"].append({"k": k, "t": line.strip()})
        s["offset"] += end
    s["sent"] = {k: t for k, t in s["sent"].items() if now - t < DEDUP}
    if not s["pending"] or now - s["last_push"] < GAP:
        if not DRY: save(s)
        return 0
    lines = [p["t"] for p in s["pending"]]
    title = "编译机提醒 %d 条" % len(lines)
    text = "\n".join(lines[:30]) + ("\n…另有 %d 条，见 ALERTS.md" % (len(lines) - 30) if len(lines) > 30 else "")
    if DRY:
        print(title); print(text); return 0
    c = kv(ENVF)
    ch = amd("### " + title + "\n\n" + text, c)
    if ch not in OK:
        ch = "ntfy-local" if ntfy(text, title, c) else ch
    ok = ch in OK or ch == "ntfy-local"
    print("%s 北京 %s %d 条 → %s" % (time.strftime("%Y-%m-%d %H:%M", time.gmtime(now + 8 * 3600)), "ok" if ok else "fail", len(lines), ch))
    if ok:
        for p in s["pending"]: s["sent"][p["k"]] = now
        s["pending"], s["last_push"] = [], now
    save(s)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
