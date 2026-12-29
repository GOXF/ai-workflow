"""只有 MCP 桥的 Windows 机器（生产机等）当一次性编译机（2026-12-13 加）。
依据：用户 2026-12-13 12:30 北京「要，他空着那么多资源不用，只需要保证他在80%的时候不进行这些就行」、12:31「生产机能接什么就接什么。门槛设置好就行」。

只由慈云调度（dispatch.py，primary）调用：GitHub 令牌留在慈云，每个任务现生成一次性注册串（jitconfig）经桥交给那台机器，跑完自动注销。
私密配置 /data/ci/config.json：
  "bridge_runners": {"prod": {"bridge_url": "https://<桥域名>/mcp/", "key_file": "/root/keys/<机器>-keyless-url.txt",
                              "dir": "D:\\aiw-ci", "max": 2, "gate": 80}}
接哪些任务（2026-12-13 改，计划 docs/plans/any-free-machine.md，用户 2026-12-13 14:32 北京「按推荐，批了」；取代原来的
「只接 windows / goxf-win，开发机的任务等它离线或排队超 grace 秒才接」）：用 caps.py 同一套匹配——任务需求 ⊆ 这台能力
（机器清单里同名条目的 os、arch、labels、tools，没有条目按 windows、x64；不另登记，用户 15:17 纠正），且需求里有 windows（Linux 专属、没写系统的不接）；
写了 goxf-win 的马上接，其余（开发机的、公共池 goxf-any 的 Windows 任务）排队超过 claim_delay 秒（默认 120，
生产机风险最高，最后出手，docs/machine-pick.md 第 4 条）才接。
门槛：CPU 使用率或内存使用率任一 ≥ gate%（默认 80）就不接新任务；可选 "cpu_gate"（CPU 单独门槛）、"min_free_gb"（可用内存下限）——
开发机只在空闲时接：cpu_gate 40、min_free_gb 4（2026-12-29，用户 13:58 北京批方案 Q5）；可选 "lock"：生产机编译锁脚本目录，
起编译机时写进 .env 的任务开始/结束钩子，和常驻编译机共用一把锁，同一时间只跑一个任务（Q4）；"tier" 编译机多带的能力档标签（默认 tier-a）；在跑的编译机 ≥ max 也不接；每轮每台最多发一个（刚起的任务还没吃上资源）。
编译机以低于正常的优先级启动，线上服务先用 CPU；任务目录 <dir>\\jobs\\<任务号>，没有编译机进程在用的下一轮删掉。
2026-12-29 winbash（用户 18:22 北京对「改调度器，让装了 bash 的 Windows 机器也接不限系统的单测，真正谁空谁接；同时把生产机调到开发机之后出手」
答「要，按建议」）：机器能力里有 bash（机器清单 "tools": ["bash"]）的桥机器，也接没写系统的公共池任务（标签含 goxf-any、
需求里没有 linux / windows / macos，其余需求仍要 ⊆ 能力）；同一轮几台都能接时按 claim_delay 从小到大挑（生产机最后）；
装了 bash、没活的桥机器也每 PROBE_EVERY 秒探测一次门槛，领单口 /capacity 才算得上它的空闲名额（快照 bridges 带 caps）。"""
import json, time, urllib.request
import caps

BASE_LABELS = {"self-hosted", "windows", "x64"}
POOL = "goxf-win"
CLAIM_DELAY = 120   # 非 goxf-win 任务排队超过这么多秒才接；桥机器配置 "claim_delay" 可改
OSES = {"linux", "windows", "macos"}
ANY_POOL = "goxf-any"   # 公共池标记：没写系统的任务只认带它的（ci-pick 这类调度机专用任务不带它，不会被桥机器接走）
PROBE_EVERY = 300   # 没活的桥机器多久探测一次门槛（给领单口 /capacity 用；快照超过 900 秒算旧）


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
            "Get-ScheduledTask -TaskName 'goxf-ci-jit-*' -ErrorAction SilentlyContinue|?{$_.State -ne 'Running'}|Unregister-ScheduledTask -Confirm:$false -ErrorAction SilentlyContinue;"
            "$fg=[math]::Round($os.FreePhysicalMemory/1MB,2);"
            "'CPU='+$cpu;'MEM='+$mem;'FREEGB='+$fg;'RUNNERS='+$p.Count;'READY='+[int](Test-Path \"$d\\dist\\run.cmd\");"
            # 2026-12-29 sched2：本机 gate（D:\\ci-gate\\gate.ps1）写的 state.json：状态码、名额、多少秒前
            "$g=$null;try{$g=Get-Content 'D:\\ci-gate\\state.json' -Raw -Encoding UTF8 -ErrorAction Stop|ConvertFrom-Json}catch{};"
            "if($g){$now=[int64]([DateTimeOffset]::UtcNow.ToUnixTimeSeconds());'GSTATE='+$g.code;'GFREE='+$g.free;'GFREEL='+[int]$g.free_light;'GAGE='+($now-[int64]$g.at)}")


def start_cmd(d, job_id, cfg, lock=None, run_as=None):
    j = f"{d}\\jobs\\{int(job_id)}"
    hook = (f"Add-Content \"$j\\.env\" 'ACTIONS_RUNNER_HOOK_JOB_STARTED={lock}\\acquire.ps1';"
            f"Add-Content \"$j\\.env\" 'ACTIONS_RUNNER_HOOK_JOB_COMPLETED={lock}\\release.ps1';"
            "Add-Content \"$j\\.env\" 'PSExecutionPolicyPreference=Bypass';") if lock else ""
    return (f"$j='{j}';Remove-Item $j -Recurse -Force -ErrorAction SilentlyContinue;"
            f"Copy-Item '{d}\\dist' $j -Recurse;"
            f"Set-Content \"$j\\.env\" \"RUNNER_TOOL_CACHE={d}\\cache\\toolcache`nnpm_config_cache={d}\\cache\\npm`nnpm_config_store_dir={d}\\cache\\pnpm-store\";"
            # shell: bash 要 Git\bin 在 PATH 里（机器 PATH 只有 Git\cmd 时会 bash: command not found）。
            # Windows 版 runner 只读 .env、不读 .path（2026-12-13 #171 写 .path 无效），所以 PATH 写进 .env
            "$gb=Join-Path $env:ProgramFiles 'Git\\bin';"
            "if(Test-Path \"$gb\\bash.exe\"){Add-Content \"$j\\.env\" ('PATH='+$gb+';'+$env:Path)};" + hook +
            (launch_as(j, cfg, run_as) if run_as else
               f"$p=Start-Process -FilePath \"$j\\run.cmd\" -ArgumentList '--jitconfig','{cfg}' -WorkingDirectory $j -WindowStyle Hidden -PassThru;") +
            "Start-Sleep 3;Get-CimInstance Win32_Process -Filter \"Name='Runner.Listener.exe'\"|?{$_.ExecutablePath -like \"$j\\*\"}|"
            "%{(Get-Process -Id $_.ProcessId).PriorityClass='BelowNormal'};'STARTED=1'")


def launch_as(j, cfg, user):
    """以低权限账户起编译机（2026-12-29 sched2，用户 15:25 北京批第 3 条）：一次性计划任务，密码只在本机
    C:\\ProgramData\\goxf-ci\\<账户>.pw（仅 SYSTEM/管理员可读）；任务名 goxf-ci-jit-<任务号>，结束后由探测清掉。"""
    tn = "goxf-ci-jit-" + j.rsplit("\\", 1)[-1]
    return (f"$pw=(Get-Content 'C:\\ProgramData\\goxf-ci\\{user}.pw' -Raw).Trim();"
            f"$a=New-ScheduledTaskAction -Execute \"$j\\run.cmd\" -Argument '--jitconfig {cfg}' -WorkingDirectory $j;"
            "$s=New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Hours 4) -Priority 7 -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries;"
            f"Register-ScheduledTask -TaskName '{tn}' -Action $a -Settings $s -User '{user}' -Password $pw -RunLevel Limited -Force|Out-Null;$pw=$null;"
            f"Start-ScheduledTask -TaskName '{tn}';")


def accepts(labels, mcaps, waited=0, delay=CLAIM_DELAY, lmap=None):
    """这台 Windows 机器能不能接：自托管、需求 ⊆ 能力，且需求里有 windows，或（winbash）没写系统、带 goxf-any、本机能力有 bash；
    goxf-win 马上接，其余排队超过 delay 秒。"""
    if not caps.self_hosted(labels): return False
    need = caps.needs(labels, lmap=caps.label_map() if lmap is None else lmap)
    ls = {caps.norm(l) for l in labels}
    if "windows" not in need and not os_free_ok(need, ls, mcaps): return False
    if not caps.can_run(need, mcaps): return False
    return POOL in ls or waited > delay


def os_free_ok(need, labels, mcaps):
    """没写系统的公共池任务（winbash）：需求里没有任何系统、标签带 goxf-any、本机装了 bash。"""
    return not (set(need) & OSES) and ANY_POOL in labels and "bash" in set(mcaps)


def gate_ok(st, gate, cpu_gate=None, min_free_gb=0, light=False):
    """有新鲜的本机 gate（≤90 秒）就只按它：状态 OK 且名额 ≥1（2026-12-29 sched2，用户 15:31 北京「调度器只按 gate 派单」）；否则按老门槛。"""
    if st and "GSTATE" in st and st.get("GAGE", 999) <= 90:
        return st.get("READY") == 1 and int(st["GSTATE"]) == 0 and st.get("GFREEL" if light else "GFREE", 0) >= 1
    return (bool(st) and st.get("READY") == 1 and st.get("CPU", 100) < min(gate, cpu_gate or gate)
            and st.get("MEM", 100) < gate and st.get("FREEGB", 0 if min_free_gb else 1) >= min_free_gb)


class BridgeRunners:
    def __init__(self, cfg, jitconfig, log, run=run_ps, machines=None):
        self.machines = cfg.get("bridge_runners", {}) or {}
        self.jitconfig, self.log, self.run = jitconfig, log, run
        self.sent = {}   # job_id -> (机器名, 交出时间)：已交出去的任务，不再重复发
        self.lmap = caps.label_map(cfg)
        self.caps = {n: caps.bridge_caps(n, cfg, machines) for n in self.machines}
        self.last = {}   # 机器名 -> 最近一次门槛探测（领单口 capacity 用）
        # 出手顺序：claim_delay 小的先挑（winbash：同一轮开发机、生产机都能接时生产机最后，docs/machine-pick.md 第 4 条）
        self.order = sorted(self.machines, key=lambda n: (self.machines[n].get("claim_delay", CLAIM_DELAY), n))

    def ok(self, name, labels, waited):
        return accepts(labels, self.caps[name], waited, self.machines[name].get("claim_delay", CLAIM_DELAY), self.lmap)

    def wants(self, labels, waited):
        """有没有哪台桥机器能接这个任务（dispatch 据此放进 WIN_QUEUED）。"""
        return any(self.ok(n, labels, waited) for n in self.machines)

    def step(self, queued, now_ids=()):
        """queued: [(排队时间 created_at, 仓库, job_id, 标签列表)]。每台机器只挑自己能接的，过门槛就发一个。返回 [(job_id, 机器名)]。"""
        live, now = set(now_ids), time.time()   # 交出去 10 分钟还没被接走（起编译机失败）就允许重发
        self.sent = {j: v for j, v in self.sent.items() if j in live and now - v[1] < 600}
        out = []
        for name in self.order:
            m = self.machines[name]
            todo = [q for q in sorted(queued) if q[2] not in self.sent and self.ok(name, q[3], caps.age(q[0]))]
            d = m.get("dir", "D:\\aiw-ci")
            if not todo:   # winbash：装了 bash 的没活也定期探测，领单口 /capacity 才知道它空不空（生产机不多探）
                if "bash" in self.caps[name] and now - self.last.get(name, {}).get("at", 0) >= m.get("probe_every", PROBE_EVERY):
                    st = parse(self.run(m, probe_cmd(d), 30))
                    self.last[name] = dict(st, ok=gate_ok(st, m.get("gate", 80), m.get("cpu_gate"), m.get("min_free_gb", 0)),
                                           max=m.get("max", 1), at=int(now), caps=sorted(self.caps[name]))
                continue
            st = parse(self.run(m, probe_cmd(d), 30))
            light = any(caps.norm(l) == "light" for l in todo[0][3])   # 轻活按 gate 的 light 画像名额（sched2）
            ok = gate_ok(st, m.get("gate", 80), m.get("cpu_gate"), m.get("min_free_gb", 0), light)
            self.last[name] = dict(st, ok=ok, max=m.get("max", 1), at=int(now), caps=sorted(self.caps[name]))
            if not ok or st.get("RUNNERS", 0) >= m.get("max", 1):
                continue
            _, repo, jid, labels = todo[0]
            want = ["self-hosted", "Windows", "X64", POOL, m.get("tier", "tier-a")] + [l for l in labels if l.lower() not in BASE_LABELS | {POOL}]
            cfg = self.jitconfig(repo, f"{name}-{repo}-{jid}", want)
            r = self.run(m, start_cmd(d, jid, cfg, m.get("lock"), m.get("run_as")), 40)
            if r and "STARTED=1" in r:
                self.sent[jid] = (name, time.time()); out.append((jid, name))
                self.log("交给", name, repo, jid, f"CPU {st.get('CPU')}% 内存 {st.get('MEM')}%")
            else:
                self.log("交给", name, "失败", repo, jid)
        return out
