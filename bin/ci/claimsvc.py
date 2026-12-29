#!/usr/bin/env python3
"""GOXF CI 领单口（2026-12-29 加，依据：用户 2026-12-29 13:58 北京批 runner 调度方案 Q1–Q11，Q7「LLY 加 JIT 领单口」）。
bot 云电脑、WZJ 这类没有 GitHub 令牌的机器，凭领单码来要一张一次性 JIT 编译机配置；GitHub 令牌只留在 LLY，只在内存里用。
接口见共用约定 sched-contract.md：POST /v1/claim、POST /v1/heartbeat、GET /v1/capacity（Caddy handle_path /ci-claim/* → 127.0.0.1:8799）。
排队任务从 dispatch.py 写的 /data/ci/queue.json 读（poolstate.py），自己不轮询 GitHub；每次发单只花 2 次接口（查任务 + 生成 JIT）。
强者优先：东京 A1 0 秒先接（它自己的调度），领单口这里 trusted 轻活（WZJ）排队 ≥20 秒、bot ≥45 秒才发（tier-c / tier-b）。
bot（非 trusted 码）只接标了 bot-ok 的任务：任务名含 bot-ok，或 /data/ci/claim/allow.json 登记 "<仓库>:<任务名开头>"。
领单码：python3 claimsvc.py mint --bot <名> [--uses N] [--ttl 6h] [--trusted] [--light-only]，码写 /root/keys/ci-claim/<名>.code（600），
codes.json 只存 sha256。list 看、revoke --bot <名> 作废。"""
import hashlib, json, math, os, secrets, sys, threading, time, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import caps

OWNER = "GOXF"
DIR = os.environ.get("CLAIM_DIR", "/data/ci/claim")
QUEUE = os.environ.get("CLAIM_QUEUE", "/data/ci/queue.json")
CONFIG = "/data/ci/config.json"
TOKEN_FILE = "/root/keys/github-pat.txt"
CODE_DIR = "/root/keys/ci-claim"
PORT = int(os.environ.get("CLAIM_PORT", "8799"))
DELAY_BOT, DELAY_TRUSTED = 45, 20      # 排队多少秒才发（tier-b / tier-c），A1 是 0 秒
CLAIM_TTL = 180                         # 发出去这么久没接上就收回、注销编译机（客户端 60 秒没开跑就自己停）
DROP_HOLD = 1800                        # bot 掉过线 30 分钟内不派
MIN_SESSION = 20                        # bot 会话剩余少于这么多分钟不派
RATE = 10                               # 同一个码两次领单至少隔这么多秒
STALE = 180                             # 快照超过这么多秒没更新就不发（调度器可能停了）
HEART = 300                             # 心跳这么久内算在线
POOL_DEFAULT = {"a1": {"cap": 3, "prefix": "a1-", "caps": ["linux", "arm64"]},
                "wzj": {"cap": 1, "prefix": "wzj-", "caps": ["linux", "x64"], "light_only": True, "heartbeat": "wzj"}}
lock = threading.Lock()
log = lambda *a: print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


def jload(name, default=None):
    try:
        with open(name if name.startswith("/") else os.path.join(DIR, name)) as f: return json.load(f)
    except (OSError, ValueError): return {} if default is None else default


def jsave(name, data, mode=0o600):
    path = os.path.join(DIR, name); tmp = path + ".tmp"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode), "w") as f: json.dump(data, f)
    os.replace(tmp, path)


def h(code): return hashlib.sha256(code.encode()).hexdigest()


import ghapi, gatehub   # 2026-12-29 sched2：ETag 条件请求；各机 gate 汇总、A1 快照接口
_GH = ghapi.Api(TOKEN_FILE, "goxf-ci-claim")
def api(method, path, body=None): return _GH(method, path, body)


def jit(repo, name, labels):
    """仓库级一次性编译机；409 = 同名残留，删掉离线的再试一次（同 dispatch.jitconfig）。"""
    path = f"/repos/{OWNER}/{repo}/actions/runners"
    body = {"name": name, "runner_group_id": 1, "labels": labels, "work_folder": "_work"}
    try: return api("POST", f"{path}/generate-jitconfig", body)["encoded_jit_config"]
    except urllib.error.HTTPError as e:
        if e.code != 409: raise
        for r in api("GET", f"{path}?per_page=100")["runners"]:
            if r["name"] == name and r["status"] != "online": api("DELETE", f"{path}/{r['id']}")
        return api("POST", f"{path}/generate-jitconfig", body)["encoded_jit_config"]


def unregister(repo, name):
    path = f"/repos/{OWNER}/{repo}/actions/runners"
    for r in api("GET", f"{path}?per_page=100")["runners"]:
        if r["name"] == name and not r.get("busy"): api("DELETE", f"{path}/{r['id']}")


_ver = {"v": None, "at": 0}
def runner_version():
    if time.time() - _ver["at"] > 86400 or not _ver["v"]:
        try: _ver.update(v=api("GET", "/repos/actions/runner/releases/latest")["tag_name"].lstrip("v"), at=time.time())
        except Exception as e: log("查编译机版本失败", repr(e)); _ver["v"] = _ver["v"] or "2.339.1"
    return _ver["v"]


# ---- 领单码 ----
def mint(bot, uses=1, ttl="6h", trusted=False, light_only=False):
    secs = int(ttl[:-1]) * {"m": 60, "h": 3600, "d": 86400}[ttl[-1]] if ttl not in ("0", "never") else 0
    code = "gxc_" + secrets.token_urlsafe(24)
    with lock:
        codes = jload("codes.json")
        codes = {k: v for k, v in codes.items() if v["bot"] != bot}   # 一个 bot 只留最新一把
        codes[h(code)] = {"bot": bot, "uses": int(uses), "exp": int(time.time()) + secs if secs else 0,
                          "trusted": trusted, "light_only": light_only, "made": int(time.time())}
        jsave("codes.json", codes)
    os.makedirs(CODE_DIR, mode=0o700, exist_ok=True)
    p = os.path.join(CODE_DIR, f"{bot}.code")
    with open(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f: f.write(code + "\n")
    return p


def check_code(header):
    """返回 (码哈希, 码信息) 或 (None, 原因)。uses ≤ 0 表示用完；uses < 0 不会出现，-1 写成不限次。"""
    code = (header or "").removeprefix("Bearer ").strip()
    if not code: return None, "bad_code"
    k = h(code); c = jload("codes.json").get(k)
    if not c: return None, "bad_code"
    if c["exp"] and time.time() > c["exp"]: return None, "bad_code"
    if c["uses"] == 0: return None, "code_used_up"
    return k, c


# ---- 发单 ----
def bot_ok(q, allow):
    name = q.get("name") or ""
    return "bot-ok" in name.lower() or any(a == q["repo"] or (a.startswith(q["repo"] + ":") and name.startswith(a[len(q["repo"]) + 1:])) for a in allow)


def eligible(q, have, trusted, light_only, lmap, allow, claimed, now):
    labels = q["labels"]; norm = {caps.norm(l) for l in labels}
    if "ci-pick" in norm or q["job_id"] in claimed: return False
    if light_only and "light" not in norm: return False
    if not trusted and not bot_ok(q, allow): return False
    if not caps.can_run(caps.needs(labels, lmap=lmap), have): return False
    return caps.age(q["created_at"], now) >= (DELAY_TRUSTED if trusted else DELAY_BOT)


def gkey(q): return q["repo"] + ":" + ",".join(sorted(l.lower() for l in q["labels"]))


GONE = {}   # job_id -> 时间：快照里还在、查 GitHub 已不在排队（快照最多晚 60 秒），2 分钟内跳过


def pick(body, c, snap, claims, lmap, allow, now):
    arch = caps.norm(body.get("arch") or "")
    if arch not in ("x64", "arm64") or caps.norm(body.get("os") or "linux") != "linux": return None
    have = {"linux", arch} | {caps.norm(t) for t in body.get("tools") or []}
    light_only = c.get("light_only") or bool(body.get("light_only"))
    # 同仓库同标签的排队 job 可互换（GitHub 派哪个都行）：按「仓库+标签」组算已发出、编译机还没开跑的单，组里跳过这么多个
    started = {r.get("runner") for r in snap.get("running", [])}
    pending = [v for v in claims.values() if now - v["at"] < CLAIM_TTL and v.get("runner") not in started]
    held = {}
    for v in pending: held[v.get("key")] = held.get(v.get("key"), 0) + 1
    live = {j for j, t in GONE.items() if now - t < 120}
    queued = snap.get("queued", [])
    for q in queued:
        if not eligible(q, have, c.get("trusted"), light_only, lmap, allow, live, now): continue
        if held.get(gkey(q), 0) > 0: held[gkey(q)] -= 1; continue
        mine = {l.lower() for l in q["labels"]} | {"self-hosted", "linux", "x64" if arch == "x64" else "arm64", "tier-b", "tier-c"}
        rivals = [o for o in queued if o["repo"] == q["repo"] and o["job_id"] != q["job_id"] and o["job_id"] not in live
                  and {l.lower() for l in o["labels"]} <= mine and not eligible(o, have, c.get("trusted"), light_only, lmap, allow, live, now + 3600)]
        if not rivals: return q   # 同仓库没有会被这台编译机误接、又不该给它的排队 job
    return None


def claim(header, body):
    now = time.time()
    k, c = check_code(header)
    if not k: return (401 if c == "bad_code" else 200), {"ok": False, "reason": c}
    bot = c["bot"]
    with lock:
        heart = jload("heart.json")
        if now - heart.get(bot, {}).get("claim_at", 0) < RATE: return 429, {"ok": False, "reason": "too_fast"}
        heart[bot] = dict(body, at=int(now), claim_at=int(now), trusted=bool(c.get("trusted"))); jsave("heart.json", heart)
    if not c.get("trusted"):
        if float(body.get("session_left_min") or 0) < MIN_SESSION: return 200, {"ok": False, "reason": "session_short"}
        if now - jload("dropped.json").get(bot, 0) < DROP_HOLD: return 200, {"ok": False, "reason": "dropped_recently"}
    snap = jload(QUEUE)
    if now - snap.get("at", 0) > STALE: return 200, {"ok": False, "reason": "no_job"}
    if isinstance(body.get("gate"), dict) and gatehub.free_of(dict(body["gate"], got=now), bool(c.get("light_only") or body.get("light_only")), now) == 0:
        return 200, {"ok": False, "reason": "gate"}   # 2026-12-29 sched2：本机 gate 说没余量
    cfg = jload(CONFIG); lmap = caps.label_map(cfg); allow = jload("allow.json", [])
    for _ in range(3):
        r = claim_one(k, c, bot, body, snap, lmap, allow, now)
        if r is not None: return r
    return 200, {"ok": False, "reason": "no_job"}


def claim_one(k, c, bot, body, snap, lmap, allow, now):
    """挑一个发出去；挑中的已不在排队返回 None（调用方再挑下一个）。"""
    with lock:
        claims = jload("claims.json")
        q = pick(body, c, snap, claims, lmap, allow, now)
        if not q: return 200, {"ok": False, "reason": "no_job"}
        claims[str(q["job_id"])] = {"bot": bot, "repo": q["repo"], "at": int(now), "runner": "", "key": gkey(q), "trusted": bool(c.get("trusted")),
                                    "light": bool(c.get("light_only") or body.get("light_only"))}; jsave("claims.json", claims)
    repo, jid = q["repo"], q["job_id"]
    try:
        st = api("GET", f"/repos/{OWNER}/{repo}/actions/jobs/{jid}")
        if st.get("status") != "queued":
            GONE[jid] = now
            with lock:
                claims = jload("claims.json"); claims.pop(str(jid), None); jsave("claims.json", claims)
            return None
        tier = "tier-c" if c.get("trusted") else "tier-b"
        arch = caps.norm(body["arch"])
        base = ["self-hosted", "linux", "X64" if arch == "x64" else "ARM64", tier]
        labels = base + [l for l in q["labels"] if l.lower() not in [b.lower() for b in base]]
        name = f"{bot if c.get('trusted') else 'bot-' + bot}-{repo}-{jid}"
        cfg_s = jit(repo, name, labels)
    except Exception as e:
        with lock:
            claims = jload("claims.json"); claims.pop(str(jid), None); jsave("claims.json", claims)
        log("发单失败", bot, repo, jid, repr(e)); return 200, {"ok": False, "reason": "no_job"}
    with lock:
        claims = jload("claims.json"); claims.setdefault(str(jid), {"bot": bot, "repo": repo, "at": int(now), "key": gkey(q)})["runner"] = name
        jsave("claims.json", claims)
        codes = jload("codes.json")
        if k in codes and codes[k]["uses"] > 0: codes[k]["uses"] -= 1; jsave("codes.json", codes)
    ver = runner_version(); a = "x64" if caps.norm(body["arch"]) == "x64" else "arm64"
    log("发单", bot, repo, jid, q.get("name"), tier)
    return 200, {"ok": True, "repo": f"{OWNER}/{repo}", "job_id": jid, "run_id": q["run_id"], "job_name": q.get("name"),
                 "runner_name": name, "labels": labels, "jit_config": cfg_s, "runner_version": ver, "tier": tier,
                 "runner_url": f"https://github.com/actions/runner/releases/download/v{ver}/actions-runner-linux-{a}-{ver}.tar.gz",
                 "claim_ttl_s": CLAIM_TTL}


def status(header, body):
    """bot 自测结果代写成提交状态（方案 §4.1a）：只许 context 以 ci-local/ 开头、只写 GOXF 的库，不扣 uses。"""
    k, c = check_code(header)
    if not k: return 401, {"ok": False, "reason": c}
    repo, sha, ctx, state = (str(body.get(x) or "") for x in ("repo", "sha", "context", "state"))
    repo = repo.removeprefix(OWNER + "/")
    if not (ctx.startswith("ci-local/") and state in ("success", "failure", "error", "pending") and len(sha) == 40
            and all(ch in "0123456789abcdef" for ch in sha) and repo and all(ch.isalnum() or ch in "-_." for ch in repo)):
        return 400, {"ok": False, "reason": "bad_args"}
    api("POST", f"/repos/{OWNER}/{repo}/statuses/{sha}", {"state": state, "context": ctx[:100],
                                                          "description": str(body.get("description") or "")[:140]})
    log("代写状态", c["bot"], repo, sha[:7], ctx, state)
    return 200, {"ok": True}


def heartbeat(header, body):
    k, c = check_code(header)
    if not k: return 401, {"ok": False, "reason": c}
    with lock:
        heart = jload("heart.json"); old = heart.get(c["bot"], {})
        heart[c["bot"]] = dict(body, at=int(time.time()), claim_at=old.get("claim_at", 0), trusted=bool(c.get("trusted"))); jsave("heart.json", heart)
        kill = jload("kill.json", {}); me = str(body.get("runner") or "")
        hit = kill.pop(me, None) if me and me.startswith(f"{c['bot']}-") or (me and me.startswith(f"bot-{c['bot']}-")) else None
        if hit: jsave("kill.json", kill); log("硬拦截：通知客户端结束编译机", c["bot"], me, hit.get("job_id"), hit.get("name"))
        old_ = [k_ for k_, v_ in kill.items() if time.time() - v_.get("at", 0) > 3600]
        if old_: [kill.pop(k_) for k_ in old_]; jsave("kill.json", kill)
    return 200, {"ok": True, "kill": bool(hit)}


# ---- 空闲名额 ----
def capacity(need, light=False, max_shards=8, min_shards=1, now=None):
    now = now or time.time()
    # winbash（2026-12-29）：need=any 表示没写系统的任务（Linux 池 + 装了 bash 的 Windows 桥机器都算名额）；不传仍按 linux
    raw = {caps.norm(n) for n in need if n}
    need = (raw - {"any"}) if "any" in raw else (raw or {"linux"})
    os_free = not (need & {"linux", "windows", "macos"})
    snap, heart, gates = jload(QUEUE), jload("heart.json"), jload("gates.json")
    pool = dict(POOL_DEFAULT, **jload("pool.json"))
    running = [r.get("runner") or "" for r in snap.get("running", [])]
    by = {}
    for name, m in pool.items():
        if m.get("light_only") and not light: continue
        if not caps.can_run(need, set(m["caps"])): continue
        if m.get("heartbeat") and now - heart.get(m["heartbeat"], {}).get("at", 0) > HEART: by[name] = 0; continue
        g = gates.get(name) if name in gates else (heart.get(m["heartbeat"], {}).get("gate") and dict(heart[m["heartbeat"]]["gate"], got=heart[m["heartbeat"]]["at"]) if m.get("heartbeat") else None)
        gf = gatehub.free_of(g, light, now)   # 2026-12-29 sched2：有 gate 就按 gate 名额（旧了算 0）
        by[name] = gf if gf is not None else (0 if name in gates else max(0, m["cap"] - sum(1 for r in running if r.startswith(m["prefix"]))))
    if "windows" in need or os_free:
        for name, b in (snap.get("bridges") or {}).items():
            if os_free and not caps.can_run(need | {"bash"}, set(b.get("caps") or [])): continue   # 没写系统：只算装了 bash 的
            fresh = now - b.get("at", 0) < 900
            used = sum(1 for r in running if r.startswith(name + "-"))
            gf = gatehub.bridge_free(b, now)
            by[name] = gf if gf is not None else (max(0, int(b.get("max", 1)) - used) if (b.get("ok") if fresh else name == "prod") else 0)
    if "windows" not in need:
        bots = [n for n, v in heart.items() if not v.get("trusted") and now - v.get("at", 0) < HEART
                and gatehub.free_of(dict(v["gate"], got=v["at"]) if isinstance(v.get("gate"), dict) else None, light, now) != 0
                and caps.can_run(need, {"linux", caps.norm(v.get("arch") or "")})]
        by["bots"] = max(0, len(bots) - sum(1 for r in running if r.startswith("bot-")))
    free = sum(by.values())
    shards = max(min_shards, min(max_shards, math.ceil(free * 1.5))) if free else min_shards
    return {"at": int(now), "need": sorted(need), "light": light, "free": free, "shards": shards,
            "max_shards": max_shards, "by": by, "queued": len(snap.get("queued", []))}


# ---- 对账与收回（2026-12-29 14:58 改：sched-bot 实测 WZJ 空等的编译机接走了重活）----
ALERTS = "/root/ops/ALERTS.md"
def alert(msg):
    log("提醒", msg)
    try:
        with open(ALERTS, "a") as f: f.write(f"- {time.strftime('%Y-%m-%d %H:%M', time.gmtime(time.time() + 8 * 3600))} 北京 · 领单口：{msg}\n")
    except OSError: pass


def reconcile_one(jid, v, ran, now, api_get=None):
    """返回 True = 这张单结束（从 claims 里删）。ran：编译机名 -> 它此刻在跑的 job（来自快照）。"""
    me = v.get("runner")
    if not me: return now - v["at"] >= CLAIM_TTL
    got = ran.get(me)
    if got:   # 编译机已开跑：对账「领 A 跑 B」
        if str(got["job_id"]) != str(jid):
            log("对账：领 A 跑 B", v["bot"], v["repo"], f"领 {jid} 跑 {got['job_id']}", got.get("name"))
            if not v.get("trusted") and "bot-ok" not in (got.get("name") or "").lower():
                alert(f"bot {v['bot']} 的编译机 {me} 接了非 bot-ok 的 job {got['repo']} {got['job_id']}（{got.get('name')}），请查")
        light = v.get("light")
        if light is None: light = any(x.get("bot") == v["bot"] and x.get("light_only") for x in jload("codes.json").values())
        if light and "light" not in {str(l).lower() for l in got.get("labels") or []}:
            # 2026-12-29 18:05 北京 sched3 硬拦截（用户 17:45 北京）：轻活编译机开跑了不带 light 标签的 job → 让客户端立即结束编译机
            # （runner 收到 shutdown 信号，job 判掉线失败；运行结束为 failure 时 redispatch 自动 rerun-failed-jobs 重排，别的编译机接）
            with lock:
                kill = jload("kill.json", {}); kill[me] = {"at": int(now), "repo": got["repo"], "job_id": got["job_id"], "name": got.get("name")}; jsave("kill.json", kill)
            alert(f"硬拦截：轻活编译机 {me}（{v['bot']}）开跑了非 light 的 job {got['repo']} {got['job_id']}（{got.get('name')}），已让其立即结束、待重排")
        return True
    if now - v["at"] < 15: return False
    st = (api_get or api)("GET", f"/repos/{OWNER}/{v['repo']}/actions/jobs/{jid}")
    other = st.get("runner_name")
    if (other and other != me) or st.get("status") == "completed" or now - v["at"] >= CLAIM_TTL:
        unregister(v["repo"], me)   # 所领 job 已被别人接走/结束/超时：立即删掉我们的编译机，免得它空等接走之后进队的别的 job
        log("收回", v["bot"], v["repo"], jid, f"被 {other} 接走" if other and other != me else st.get("status"), "已删编译机", me)
        return True
    return False


def expire_loop():
    while True:
        time.sleep(15)
        try:
            now = time.time()
            ran = {r.get("runner"): r for r in jload(QUEUE).get("running", []) if r.get("runner")}
            with lock: todo = dict(jload("claims.json"))
            done = []
            for jid, v in todo.items():
                try:
                    if reconcile_one(jid, v, ran, now): done.append(jid)
                except Exception as e: log("对账失败", jid, repr(e))
            if done:
                with lock:
                    claims = jload("claims.json")
                    for j in done: claims.pop(j, None)
                    jsave("claims.json", claims)
        except Exception as e: log("收回出错", repr(e))


class H(BaseHTTPRequestHandler):
    def reply(self, code, data):
        b = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        if u.path.rstrip("/") == "/v1/capacity":
            need = (q.get("need") or ["linux"])[0].split(",")
            try: mx, mn = int((q.get("max_shards") or [8])[0]), int((q.get("min_shards") or [1])[0])
            except ValueError: return self.reply(400, {"ok": False, "reason": "bad_args"})
            return self.reply(200, capacity(need, (q.get("light") or ["0"])[0] in ("1", "true"), max(1, min(mx, 64)), max(1, mn)))
        self.reply(404, {"ok": False})

    def do_POST(self):
        path = urlparse(self.path).path.rstrip("/")
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(min(n, 65536)) or b"{}") if n else {}
            if not isinstance(body, dict): raise ValueError
        except ValueError: return self.reply(400, {"ok": False, "reason": "bad_json"})
        if path == "/v1/queue":
            try: return self.reply(*gatehub.queue(self.headers.get("Authorization"), body, jload, jsave, lock, QUEUE, log))
            except Exception as e: log("出错", path, repr(e)); return self.reply(500, {"ok": False, "reason": "server_error"})
        fn = {"/v1/claim": claim, "/v1/heartbeat": heartbeat, "/v1/status": status}.get(path)
        if not fn: return self.reply(404, {"ok": False})
        try: self.reply(*fn(self.headers.get("Authorization"), body))
        except Exception as e: log("出错", path, repr(e)); self.reply(500, {"ok": False, "reason": "server_error"})

    def log_message(self, *a): pass   # 不记请求行（里面没有码，但也不需要）


def main(argv):
    os.makedirs(DIR, mode=0o700, exist_ok=True)
    if len(argv) > 1 and argv[1] == "mint":
        a = argv[2:]; get = lambda k, d=None: a[a.index(k) + 1] if k in a else d
        bot = get("--bot")
        if not bot or not all(ch.isalnum() or ch in "-_" for ch in bot): sys.exit("--bot 只能字母数字 - _")
        uses = int(get("--uses", "1")); print("码已写入", mint(bot, -1 if uses < 0 else uses, get("--ttl", "6h"), "--trusted" in a, "--light-only" in a)); return
    if len(argv) > 1 and argv[1] == "list":
        for v in jload("codes.json").values(): print(json.dumps({k: v[k] for k in ("bot", "uses", "exp", "trusted", "light_only")}, ensure_ascii=False))
        return
    if len(argv) > 1 and argv[1] == "revoke":
        bot = argv[argv.index("--bot") + 1]
        with lock: jsave("codes.json", {k: v for k, v in jload("codes.json").items() if v["bot"] != bot})
        print("已作废", bot); return
    threading.Thread(target=expire_loop, daemon=True).start()
    log("领单口启动", f"127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()


if __name__ == "__main__":
    main(sys.argv)
