"""只有 MCP 桥的 Windows 机器（生产机等）当一次性编译机（2026-12-13 加）。
依据：用户 2026-12-13 12:30 北京「要，他空着那么多资源不用，只需要保证他在80%的时候不进行这些就行」、12:31「生产机能接什么就接什么。门槛设置好就行」。

只由慈云调度（dispatch.py，primary）调用：GitHub 令牌留在慈云，每个任务现生成一次性注册串（jitconfig）经桥交给那台机器，跑完自动注销。
私密配置 /data/ci/config.json：
  "bridge_runners": {"prod": {"bridge_url": "https://<桥域名>/mcp/", "key_file": "/root/keys/<机器>-keyless-url.txt",
                              "dir": "D:\\aiw-ci", "max": 2, "gate": 80}}
接哪些任务：任务要的标签都在这台机器能给的范围内——self-hosted、windows、x64、goxf-win（项目写 runs-on: [self-hosted, goxf-win]
表示「Windows 能跑，谁空谁接」），以及排给某个开发机、开发机忙或离线排队超过 grace 秒的 Windows 任务（带上开发机标签接）。
门槛：CPU 使用率或内存使用率任一 ≥ gate%（默认 80）就不接新任务；在跑的编译机 ≥ max 也不接；每轮每台最多发一个（刚起的任务还没吃上资源）。
编译机以低于正常的优先级启动，线上服务先用 CPU；任务目录 <dir>\\jobs\\<任务号>，没有编译机进程在用的下一轮删掉。"""
import json, time, urllib.request

BASE_LABELS = {"self-hosted", "windows", "x64"}
POOL = "goxf-win"


def post(url, body, sid, timeout):
    h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if sid: h["Mcp-Session-Id"] = sid
    r = urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), h), timeout=timeout)
    t = r.read().decode("utf-8", "replace")
    i = t.find("{")
    return r.headers.get("mcp-session-id") or sid, (json.loads(t[i:t.rfind("}") + 1]) if i >= 0 else {})


def run_ps(m, cmd, timeout=40, post=post):
    """经桥跑一段 PowerShell，返回输出文字；连不上返回 None。地址里的密钥只在内存里拼，不打印、不记日志。"""
    try:
        url = m["bridge_url"] + open(m["key_file"]).read().strip()
        sid, _ = post(url, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "goxf-ci", "version": "1"}}}, None, 15)
        post(url, {"jsonrpc": "2.0", "method": "notifications/initialized"}, sid, 15)
        _, d = post(url, {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                          "params": {"name": "run_command", "arguments": {"command": cmd, "timeout_sec": timeout}}}, sid, timeout + 10)
    except Exception:
        return None
    res = (d or {}).get("result") or {}
    if not res or res.get("isError"): return None
    return "\n".join(c.get("text", "") for c in res.get("content", []))


def parse(text):
    out = {}
    for line in (text or "").splitlines():
        k, _, v = line.strip().partition("=")
        if k.isupper() and v:
            try: out[k] = float(v)
            except ValueError: pass
    return out


def probe_cmd(d):
    return (f"$d='{d}';"
            "$cpu=(Get-CimInstance Win32_Processor|Measure-Object LoadPercentage -Average).Average;"
            "$os=Get-CimInstance Win32_OperatingSystem;"
            "$mem=[math]::Round(100-100*$os.FreePhysicalMemory/$os.TotalVisibleMemorySize,1);"
            "$p=@(Get-CimInstance Win32_Process -Filter \"Name='Runner.Listener.exe'\"|?{$_.ExecutablePath -like \"$d\\jobs\\*\"});"
            "$used=@($p|%{($_.ExecutablePath -split '\\\\')[-3]});"
            "Get-ChildItem \"$d\\jobs\" -Directory -ErrorAction SilentlyContinue|?{$used -notcontains $_.Name -and $_.CreationTime -lt (Get-Date).AddMinutes(-3)}|"
            "%{Remove-Item $_.FullName -Recurse -Force -ErrorAction SilentlyContinue};"
            "'CPU='+$cpu;'MEM='+$mem;'RUNNERS='+$p.Count;'READY='+[int](Test-Path \"$d\\dist\\run.cmd\")")


def start_cmd(d, job_id, cfg):
    j = f"{d}\\jobs\\{int(job_id)}"
    return (f"$j='{j}';Remove-Item $j -Recurse -Force -ErrorAction SilentlyContinue;"
            f"Copy-Item '{d}\\dist' $j -Recurse;"
            f"Set-Content \"$j\\.env\" \"RUNNER_TOOL_CACHE={d}\\cache\\toolcache`nnpm_config_cache={d}\\cache\\npm`nnpm_config_store_dir={d}\\cache\\pnpm-store\";"
            f"$p=Start-Process -FilePath \"$j\\run.cmd\" -ArgumentList '--jitconfig','{cfg}' -WorkingDirectory $j -WindowStyle Hidden -PassThru;"
            "Start-Sleep 3;Get-CimInstance Win32_Process -Filter \"Name='Runner.Listener.exe'\"|?{$_.ExecutablePath -like \"$j\\*\"}|"
            "%{(Get-Process -Id $_.ProcessId).PriorityClass='BelowNormal'};'STARTED=1'")


def accepts(labels, dev_label=None, dev_waiting=False):
    """这台 Windows 机器能不能接：任务要的标签全在它能给的范围里，并且是 Windows 任务或写了 goxf-win。"""
    ls = {l.lower() for l in labels}
    ok = BASE_LABELS | {POOL}
    if dev_label and dev_waiting: ok = ok | {dev_label.lower()}
    if not ls <= ok or "self-hosted" not in ls: return False
    return "windows" in ls or POOL in ls


def gate_ok(st, gate):
    return bool(st) and st.get("READY") == 1 and st.get("CPU", 100) < gate and st.get("MEM", 100) < gate


class BridgeRunners:
    def __init__(self, cfg, jitconfig, log, run=run_ps):
        self.machines = cfg.get("bridge_runners", {}) or {}
        self.jitconfig, self.log, self.run = jitconfig, log, run
        self.sent = {}   # job_id -> (机器名, 交出时间)：已交出去的任务，不再重复发

    def step(self, queued, now_ids=()):
        """queued: [(排队先后, 仓库, job_id, 标签列表)]，只含本机器能接的。每台机器过门槛就发一个。返回 [(job_id, 机器名)]。"""
        live, now = set(now_ids), time.time()   # 交出去 10 分钟还没被接走（起编译机失败）就允许重发
        self.sent = {j: v for j, v in self.sent.items() if j in live and now - v[1] < 600}
        out = []
        for name, m in self.machines.items():
            todo = [q for q in sorted(queued) if q[2] not in self.sent]
            if not todo: break
            d = m.get("dir", "D:\\aiw-ci")
            st = parse(self.run(m, probe_cmd(d), 30))
            if not gate_ok(st, m.get("gate", 80)) or st.get("RUNNERS", 0) >= m.get("max", 1):
                continue
            _, repo, jid, labels = todo[0]
            want = ["self-hosted", "Windows", "X64", POOL] + [l for l in labels if l.lower() not in BASE_LABELS | {POOL}]
            cfg = self.jitconfig(repo, f"{name}-{repo}-{jid}", want)
            r = self.run(m, start_cmd(d, jid, cfg), 40)
            if r and "STARTED=1" in r:
                self.sent[jid] = (name, time.time()); out.append((jid, name))
                self.log("交给", name, repo, jid, f"CPU {st.get('CPU')}% 内存 {st.get('MEM')}%")
            else:
                self.log("交给", name, "失败", repo, jid)
        return out
