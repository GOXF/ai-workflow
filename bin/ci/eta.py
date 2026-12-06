#!/usr/bin/env python3
"""开编即报时（2026-12-03 用户要）：GOXF 仓库的 PR 一开始编译，就在 PR 下写「预计 xx:xx（北京）编完」，编完改成结果。
服务器常驻服务 goxf-eta 跑本文件（和调度 goxf-ci 分开，出错不影响派任务）。每分钟：
  只看最近 6 小时推送过的仓库（省接口次数）→ 列 PR 触发的运行 → 每个 PR 只留一条评论（带标记 goxf-eta），内容变了才改写。
预计时间 = 这次开始排队的时间 + 同一流程最近 5 次成功运行的用时中位数（含排队；重跑按重跑开始算）。push 触发、没有 PR 的运行不写。
令牌读 /root/keys/github-pat.txt（只在内存里用）；状态存 /data/ci/eta-state.json。
用法：eta.py（常驻）；eta.py --once（跑一轮就退出，测试用；测试时加环境变量 ETA_ONLY=<仓库> 只碰测试仓库）。
顺带每 10 分钟盯一次 PR 的「负责」行和超时无进度，见 prwatch.py（2026-12-06 加）；eta.py --report 只打印判定、不写任何东西。"""
import calendar, json, os, statistics, sys, time, urllib.error, urllib.request
import prwatch

OWNER = "GOXF"
TOKEN_FILE = "/root/keys/github-pat.txt"
STATE = os.environ.get("ETA_STATE", "/data/ci/eta-state.json")
POLL = 60
RECENT = 6 * 3600     # 只看这么久内推送过的仓库、创建的运行
FRESH = 15 * 60       # 没写过评论的 PR，运行都结束超过这么久就不补写（服务刚启动时不翻旧账）
SAMPLES = 5
MARK = "<!-- goxf-eta -->"
BJ = 8 * 3600
ICON = {"success": "✅ 通过", "failure": "❌ 失败", "cancelled": "⏹ 已取消", "skipped": "⏭ 跳过",
        "timed_out": "❌ 超时", "action_required": "⏸ 等审批", "neutral": "✅ 完成", "startup_failure": "❌ 没起来"}

def ts(s):
    return calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M:%SZ")) if s else None

def started(r):   # 重跑时 created_at 不变，用这次尝试的开始时间
    return ts(r.get("run_started_at") or r["created_at"])

def bj(t):
    return time.strftime("%H:%M", time.gmtime(t + BJ))

def mins(sec):
    return max(1, round(sec / 60))

def line(run, eta, n, now):
    """一个流程一行。run 只用 name/status/conclusion/created_at/updated_at/html_url。eta 为 None 表示没历史。"""
    name, start, url = run["name"], started(run), run["html_url"]
    if run["status"] != "completed":
        if eta is None:
            return f"- ⏳ {name}：{bj(start)} 开始排队，暂无历史用时，算不出预计 [日志]({url})"
        if now > eta:
            return f"- ⏳ {name}：原预计 {bj(eta)}（北京）编完，已超出 {mins(now - eta)} 分钟，还在跑 [日志]({url})"
        return (f"- ⏳ {name}：预计 **{bj(eta)}（北京）** 编完（{bj(start)} 开始排队，"
                f"按最近 {n} 次用时中位数 {mins(eta - start)} 分钟）[日志]({url})")
    end = ts(run["updated_at"])
    res = ICON.get(run["conclusion"] or "", "结束（%s）" % run["conclusion"])
    tail = f"，原预计 {bj(eta)}" if eta else ""
    return f"- {res} {name}：{bj(end)}（北京）编完，用时 {mins(end - start)} 分钟{tail} [日志]({url})"

def body(sha, lines):
    return (f"{MARK}\n**编译进度**（提交 `{sha[:7]}`，服务器每分钟自动更新，时间为北京时间）\n\n"
            + "\n".join(lines) + "\n")

def latest_per_pr(runs, prs_of):
    """runs -> {pr号: (头提交, [每个流程最新一次运行])}，只取每个 PR 最新提交的运行。"""
    by = {}
    for r in runs:
        if not r["event"].startswith("pull_request"): continue
        for n in prs_of(r): by.setdefault(n, []).append(r)
    out = {}
    for n, rs in by.items():
        rs.sort(key=lambda r: (r["created_at"], r.get("run_attempt", 1)))
        sha = rs[-1]["head_sha"]
        wf = {}
        for r in rs:
            if r["head_sha"] == sha: wf[r["workflow_id"]] = r
        out[n] = (sha, sorted(wf.values(), key=lambda r: r["name"]))
    return out

# ---- 以下连 GitHub ----
def api(method, path, body=None):
    with open(TOKEN_FILE) as f: tok = f.read().strip()
    req = urllib.request.Request("https://api.github.com" + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "goxf-eta"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"null")

def gql(query, variables):
    r = api("POST", "/graphql", {"query": query, "variables": variables})
    if r.get("errors"): raise RuntimeError("GraphQL: " + str(r["errors"])[:200])
    return r

def log(*a):
    print(time.strftime("%m-%d %H:%M:%S", time.gmtime(time.time() + BJ)), *a, flush=True)

def load():
    try:
        with open(STATE) as f: return json.load(f)
    except (FileNotFoundError, ValueError): return {"pr": {}, "wf": {}, "eta": {}}

def save(st):
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f: json.dump(st, f)
    os.replace(tmp, STATE)

_repos, _repos_at = [], 0
def recent_repos(now):
    global _repos, _repos_at
    if now - _repos_at > 300:
        rs = api("GET", "/user/repos?affiliation=owner&sort=pushed&per_page=50")
        _repos = [r["name"] for r in rs if r["owner"]["login"] == OWNER and not r["archived"]
                  and r.get("pushed_at") and now - ts(r["pushed_at"]) < RECENT]
        only = os.environ.get("ETA_ONLY")   # 测试时只看这几个仓库（逗号分隔）
        if only: _repos = [r for r in _repos if r in only.split(",")]
        _repos_at = now
    return _repos

def median(st, repo, wf, now):
    k = f"{repo}/{wf}"
    c = st["wf"].get(k)
    if not c or now - c[2] > 3600:
        rs = api("GET", f"/repos/{OWNER}/{repo}/actions/workflows/{wf}/runs?status=success&per_page={SAMPLES}")["workflow_runs"]
        d = [ts(r["updated_at"]) - started(r) for r in rs]
        c = [statistics.median(d) if d else None, len(d), now]
        st["wf"][k] = c
    return c[0], c[1]

_pulls = {}
def prs_of(repo):
    def f(r):
        if r.get("pull_requests"): return [p["number"] for p in r["pull_requests"]]
        k = (repo, r["head_sha"])   # 外部 fork 的 PR，运行里不带 PR 号
        if k not in _pulls:
            try: _pulls[k] = [p["number"] for p in api("GET", f"/repos/{OWNER}/{repo}/commits/{r['head_sha']}/pulls") if p["state"] == "open"]
            except urllib.error.HTTPError: _pulls[k] = []
        return _pulls[k]
    return f

def find_comment(repo, n):
    page = 1
    while True:
        cs = api("GET", f"/repos/{OWNER}/{repo}/issues/{n}/comments?per_page=100&page={page}")
        for c in cs:
            if c["body"].startswith(MARK): return c["id"]
        if len(cs) < 100: return None
        page += 1

def step(st, now):
    for repo in recent_repos(now):
        runs = [r for r in api("GET", f"/repos/{OWNER}/{repo}/actions/runs?per_page=30")["workflow_runs"]
                if now - ts(r["created_at"]) < RECENT]
        for n, (sha, rs) in latest_per_pr(runs, prs_of(repo)).items():
            key = f"{repo}#{n}"
            have = st["pr"].get(key)
            if not have and all(r["status"] == "completed" and now - ts(r["updated_at"]) > FRESH for r in rs):
                continue
            lines = []
            for r in rs:
                rid = str(r["id"]) + "/" + str(r.get("run_attempt", 1))
                if rid not in st["eta"]:
                    m, cnt = median(st, repo, r["workflow_id"], now)
                    st["eta"][rid] = [started(r) + m if m else None, cnt, now]
                eta, cnt, _ = st["eta"][rid]
                lines.append(line(r, eta, cnt, now))
            text = body(sha, lines)
            if have and have.get("body") == text: continue
            cid = have["id"] if have else find_comment(repo, n)
            if cid:
                api("PATCH", f"/repos/{OWNER}/{repo}/issues/comments/{cid}", {"body": text})
            else:
                cid = api("POST", f"/repos/{OWNER}/{repo}/issues/{n}/comments", {"body": text})["id"]
            st["pr"][key] = {"id": cid, "body": text, "at": now}
            log("更新", key, sha[:7], len(lines), "个流程")
    old = now - 2 * RECENT   # 清旧状态
    st["pr"] = {k: v for k, v in st["pr"].items() if v["at"] > old}
    st["eta"] = {k: v for k, v in st["eta"].items() if v[2] > old}

def watch(st, now, report=False):
    if not report and now - st.get("watch_at", 0) < prwatch.WATCH_EVERY: return
    prwatch.step(st, now, gql, api, log, OWNER, ts, report)
    if not report: st["watch_at"] = now

def main():
    once = "--once" in sys.argv
    if "--report" in sys.argv:
        return watch(load(), time.time(), report=True)
    st = load()
    while True:
        try:
            step(st, time.time())
            try: watch(st, time.time())
            except Exception as e: log("盯 PR 出错", repr(e)[:200])
            save(st)
        except urllib.error.HTTPError as e:
            log("GitHub 接口错误", e.code, e.reason)
        except Exception as e:
            log("出错", repr(e))
        if once: return
        time.sleep(POLL)

if __name__ == "__main__":
    main()
