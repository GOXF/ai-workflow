"""GitHub REST 调用 + ETag 条件请求缓存（2026-12-29 Hark sched2，依据：用户 15:25 北京批「治 403：LLY 侧请求尽量用 ETag 条件请求减少计数」）。
GET 带上次的 ETag（If-None-Match），GitHub 回 304 时用缓存，304 不计入 REST 额度。只缓存原始字节，每次重新解析，调用方改了结果不影响缓存。
stats() 给日志用：本进程各状态码次数、最近一次剩余额度。令牌每次从文件读，只在内存里用，不打印。"""
import json, threading, time, urllib.error, urllib.request

class Api:
    def __init__(self, token_file, ua, max_entries=4000):
        self.token_file, self.ua, self.max = token_file, ua, max_entries
        self.cache, self.lock = {}, threading.Lock()
        self.n = {"200": 0, "304": 0, "err": 0, "remaining": None, "since": time.time()}

    def __call__(self, method, path, body=None):
        with open(self.token_file) as f: tok = f.read().strip()
        h = {"Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json",
             "X-GitHub-Api-Version": "2022-11-28", "User-Agent": self.ua}
        with self.lock: hit = self.cache.get(path) if method == "GET" else None
        if hit: h["If-None-Match"] = hit[0]
        req = urllib.request.Request("https://api.github.com" + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read() or b"null"
                self.n["200"] += 1; self.n["remaining"] = r.headers.get("X-RateLimit-Remaining")
                et = r.headers.get("ETag")
                if method == "GET" and et:
                    with self.lock:
                        if len(self.cache) >= self.max: self.cache.clear()
                        self.cache[path] = (et, raw)
                return json.loads(raw)
        except urllib.error.HTTPError as e:
            if e.code == 304 and hit:
                self.n["304"] += 1; return json.loads(hit[1])
            self.n["err"] += 1; raise

    def stats(self, reset=False):
        s = dict(self.n)
        if reset: self.n.update({"200": 0, "304": 0, "err": 0, "since": time.time()})
        return s
