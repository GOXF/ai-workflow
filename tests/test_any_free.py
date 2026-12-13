"""所有编译任务谁空谁接（2026-12-13，计划 docs/plans/any-free-machine.md）离线测试：python3 tests/test_any_free.py
不连 GitHub、不起编译机、不杀真进程。覆盖：需求映射、能力从机器清单推出（15:17 北京用户纠正：不另登记能力）、清单缺失退回实测、
tools 匹配、清单容量优先、延迟认领、no_reassign、重复认领清理、桥匹配。"""
import importlib.util, json, os, sys, tempfile, time
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "bin", "ci"))
import caps, settings, bridgerun, reap

# ---- 需求映射 ----
CFG = {"dev_runners": {"app": {"label": "app-dev", "reassign": True}, "win": "Win-Dev"}}
L = caps.label_map(CFG)
assert caps.needs(["self-hosted", "goxf-server"], lmap=L) == {"linux", "x64"}   # 保守按必须 x86（待用户拍板）
assert caps.needs(["self-hosted", "goxf-a1", "light"], lmap=L) == {"linux"}
assert caps.needs(["self-hosted", "goxf-win"], lmap=L) == {"windows"}
assert caps.needs(["self-hosted", "goxf-any", "Linux", "ARM64"], lmap=L) == {"linux", "arm64"}
assert caps.needs(["self-hosted", "X64", "aarch64", "AMD64"], lmap=L) == {"x64", "arm64"}
assert caps.needs(["self-hosted", "app-dev"], lmap=L) == {"windows"}            # 开发机标签按 Windows 算（用户批）
assert caps.needs(["self-hosted", "win-dev"], lmap=L) == {"windows"}            # 字符串写法、大小写归一
assert caps.needs(["self-hosted", "ci-pick"], lmap=L) == set()
assert caps.needs(["self-hosted", "goxf-any", "linux", "docker"], lmap=L) == {"linux", "docker"}   # 不认识的原样当需求
L2 = caps.label_map(dict(CFG, label_needs={"goxf-server": ["linux"], "app-dev": "linux"}))
assert caps.needs(["self-hosted", "goxf-server"], lmap=L2) == {"linux"}         # 私密配置覆盖默认（如用户定只要 linux）
assert caps.needs(["self-hosted", "app-dev"], lmap=L2) == {"linux"}             # 也能覆盖开发机
assert caps.needs(["self-hosted", "goxf-a1"], cfg={}) == {"linux"}
print("需求映射 通过")

# ---- 机器能力：从机器清单推出，不另登记 ----
TMP = tempfile.mkdtemp()
MLIST = [
    {"name": "github-public", "kind": "github"},
    {"name": "a1", "kind": "ci", "os": "linux", "arch": "aarch64", "labels": ["goxf-a1"], "max_heavy": 3},
    {"name": "main-server", "kind": "server", "os": "linux", "arch": "x86_64", "labels": ["goxf-server"],
     "mem_per_heavy": 1.5, "mem_reserve": 1, "tools": ["Docker"]},
    {"name": "dev-1", "kind": "dev", "os": "windows", "labels": ["app-dev"]},
    {"name": "prod", "kind": "prod", "os": "windows", "connect": "mcp-bridge", "tools": ["node"]},
    {"name": "tokyo-amd", "kind": "server", "os": "linux", "arch": "x86_64", "tools": ["rust-xwin"], "can_run": False},
]
MF = os.path.join(TMP, "machines.json")
json.dump(MLIST, open(MF, "w"))
M = caps.load_machines(MF)
assert caps.load_machines(os.path.join(TMP, "没有.json")) is None
bad = os.path.join(TMP, "bad.json"); open(bad, "w").write("{坏")
assert caps.load_machines(bad) is None
assert settings.load(env={"GOXF_CI_MACHINES": MF})["machines"] == MF and "caps" not in settings.DEFAULTS
srv = settings.load(env={}, cpus=8, machine="x86_64")
a1f = os.path.join(ROOT, "bin", "ci", "a1", "settings.json")
a1 = settings.load(env={"GOXF_CI_SETTINGS": a1f}, cpus=4, machine="aarch64")
assert srv["claim_delay"] == 60 and a1["claim_delay"] == 0                         # A1 先出手
assert (a1["mem_per_heavy_gb"], a1["mem_reserve_gb"]) == (3.0, 2.0)
assert settings.load(env={"GOXF_CI_CLAIM_DELAY": "5"})["claim_delay"] == 5.0
# 清单里的本机条目（按 labels 含本机标签找）：x64 Linux 主服务器、aarch64 的 A1
assert caps.find_self(M, "goxf-server")["name"] == "main-server" and caps.find_self(M, "nobody") is None
SC = caps.own_caps(srv, M, system="Linux")
AC = caps.own_caps(a1, M, system="Linux")
assert SC == {"linux", "x64", "goxf-server", "docker"}, SC
assert AC == {"linux", "arm64", "goxf-a1"}, AC
assert caps.own_caps(dict(srv, arch="arm64"), M) == SC                          # 有清单条目以清单为准（不看设定 arch）
# 清单缺失 / 没有本机条目：退回本机实测（系统 + 架构 + 本机标签），调度不停
assert caps.own_caps(srv, None, system="Linux") == {"linux", "x64", "goxf-server"}
assert caps.own_caps(a1, None, system="Linux") == {"linux", "arm64", "goxf-a1"}
assert caps.own_caps(dict(srv, label="goxf-new"), M, system="Linux") == {"linux", "x64", "goxf-new"}
assert caps.own_caps(dict(srv, label="goxf-mac", arch="arm64"), None, system="Darwin") == {"macos", "arm64", "goxf-mac"}
assert caps.machine_caps({"os": "linux", "labels": ["goxf-x"]}, "arm64") == {"linux", "arm64", "goxf-x"}   # 条目没写 arch 用实测
# 容量：清单写了 mem_per_heavy / mem_reserve 优先，设定只作默认
s2 = caps.apply_capacity(dict(srv), caps.find_self(M, "goxf-server"))
assert (s2["mem_per_heavy_gb"], s2["mem_reserve_gb"]) == (1.5, 1.0)
s3 = caps.apply_capacity(dict(a1), caps.find_self(M, "goxf-a1"))
assert (s3["mem_per_heavy_gb"], s3["mem_reserve_gb"]) == (3.0, 2.0)               # 清单没写：用设定
assert caps.apply_capacity(dict(a1), None)["mem_per_heavy_gb"] == 3.0
J = lambda *l: caps.needs(["self-hosted"] + list(l), lmap=L)
# x64 Linux 机器：接 linux / x64，不接 arm64、windows
assert caps.can_run(J("goxf-any", "linux"), SC) and caps.can_run(J("goxf-any", "linux", "x64"), SC)
assert caps.can_run(J("goxf-server"), SC) and caps.can_run(J("goxf-a1"), SC)
assert not caps.can_run(J("goxf-any", "linux", "arm64"), SC) and not caps.can_run(J("goxf-any", "windows"), SC)
assert not caps.can_run(J("app-dev"), SC) and not caps.can_run(J("goxf-win"), SC)
# aarch64 机器：接 goxf-a1、linux、arm64，不接 goxf-server（保守按 x86）、x64
assert caps.can_run(J("goxf-a1"), AC) and caps.can_run(J("goxf-any", "linux", "arm64"), AC)
assert not caps.can_run(J("goxf-server"), AC) and not caps.can_run(J("goxf-any", "linux", "x64"), AC)
assert caps.can_run(caps.needs(["self-hosted", "goxf-server"], lmap=L2), AC)     # label_needs 改成只 linux 后 A1 也接
# tools：清单可选字段，列了才接；没列视为不能接（谁都没有则提醒）
assert caps.can_run(J("goxf-any", "linux", "docker"), SC) and not caps.can_run(J("goxf-any", "linux", "docker"), AC)
assert not caps.can_run(J("goxf-any", "linux", "rust-xwin"), SC)
pool = caps.pool_caps(srv, CFG, {"prod": {}}, M, system="Linux")
assert caps.anyone(J("goxf-any", "linux", "arm64"), pool) and caps.anyone(J("app-dev"), pool)
assert caps.anyone(J("goxf-any", "windows", "node"), pool)
assert not caps.anyone(J("goxf-any", "linux", "rust-xwin"), pool)               # can_run false 的机器不算
assert not caps.anyone(J("goxf-any", "macos"), pool) and not caps.anyone(J("goxf-any", "windows", "arm64"), pool)
pool0 = caps.pool_caps(srv, CFG, {"prod": {}}, None, system="Linux")            # 清单读不到：按默认猜测
assert caps.anyone(J("goxf-any", "linux", "arm64"), pool0) and not caps.anyone(J("goxf-any", "linux", "docker"), pool0)
# 桥机器：清单同名 kind prod/dev、os windows 推出；找不到按 windows + x64
assert caps.bridge_caps("prod", CFG, M) == {"windows", "x64", "node", "app-dev", "win-dev"}
assert caps.bridge_caps("dev-1", {}, M) == {"windows", "x64", "app-dev"}
assert caps.bridge_caps("main-server", {}, M) == {"windows", "x64"}             # 不是 prod/dev Windows：不套用
assert caps.bridge_caps("prod", {}, None) == {"windows", "x64"}
print("能力匹配 通过")

# ---- dispatch.classify：延迟认领、no_reassign、只提醒 ----
spec = importlib.util.spec_from_file_location("d", os.path.join(ROOT, "bin", "ci", "dispatch.py"))
d = importlib.util.module_from_spec(spec); spec.loader.exec_module(d)
d.ALERTS = tempfile.mktemp()
alerts = lambda: open(d.ALERTS).read() if os.path.exists(d.ALERTS) else ""
iso = lambda ago: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - ago))
job = lambda i, ago, *l, name="": {"id": i, "labels": ["self-hosted"] + list(l), "created_at": iso(ago), "name": name}
d.LMAP, d.MY_CAPS, d.CLAIM_DELAY = L, SC, 60
d.POOL_CAPS[:] = pool
w = d.DevWatch()
assert "goxf-any" in d.PEERS and "goxf-a1" in d.PEERS
assert d.classify("r", job(1, 5, "goxf-server"), w) is False                   # 本机标签：照旧马上接
assert d.classify("r", job(2, 5, "goxf-server", "light"), w) is True
assert d.classify("r", job(3, 30, "goxf-a1"), w) is None                       # 别台标签：没超 claim_delay 先等
assert d.classify("r", job(3, 90, "goxf-a1"), w) == ("any", ("self-hosted", "goxf-a1"))   # 超了：谁空谁接，不等 A1 离线
assert d.classify("r", job(31, 900, "goxf-any", "linux", "docker"), w) == ("any", ("self-hosted", "goxf-any", "linux", "docker"))   # 清单 tools 有 docker
k = d.classify("r", job(4, 90, "goxf-any", "linux", "light"), w)
assert k == ("any", ("self-hosted", "goxf-any", "linux", "light")) and not d.is_heavy(k)
assert d.classify("r", job(5, 900, "goxf-any", "linux", "arm64"), w) is None   # ARM 任务主服务器不接
assert d.classify("r", {"id": 6, "labels": ["ubuntu-latest"], "created_at": iso(900)}, w) is None   # GitHub 自带机器
assert d.classify("app", job(7, 900, "app-dev"), w) is None                     # 开发机任务按 Windows：Linux 不接
assert alerts() == ""                                                           # 别的机器能跑：不提醒
assert d.classify("r", job(8, 900, "goxf-any", "macos"), w) is None
assert d.classify("r", job(8, 900, "goxf-any", "macos"), w) is None
assert alerts().count("没有自建编译机能跑") == 1                                 # 谁都跑不了：只提醒一次
assert d.classify("r", job(9, 60, "goxf-any", "macos"), w) is None and alerts().count("没有自建编译机能跑") == 1   # 刚排队不提醒
# no_reassign：主服务器不按能力接，本机标签照接
d.NO_REASSIGN = ["GoPlus:后端", "solo"]
assert d.classify("GoPlus", job(10, 900, "goxf-a1", name="后端 pytest"), w) is None
assert d.classify("GoPlus", job(11, 900, "goxf-a1", name="前端 node --test"), w) == ("any", ("self-hosted", "goxf-a1"))
assert d.classify("solo", job(12, 900, "goxf-any", "linux"), w) is None
assert d.classify("solo", job(13, 900, "goxf-server"), w) is False
assert d.classify("GoPlusX", job(14, 900, "goxf-a1", name="后端 pytest"), w) is not None
d.NO_REASSIGN = []
# A1（secondary）：claim_delay 0，马上接公共池的 linux 任务；不读 no_reassign
d.MY_CAPS, d.CLAIM_DELAY, d.LABEL = AC, 0, "goxf-a1"
assert d.classify("GoPlus", job(15, 2, "goxf-any", "linux", name="后端 pytest"), w) == ("any", ("self-hosted", "goxf-any", "linux"))
assert d.classify("r", job(16, 2, "goxf-a1"), w) is False
assert d.classify("r", job(17, 2, "goxf-any", "linux", "x64"), w) is None
assert d.classify("r", job(18, 2, "goxf-server"), w) is None                    # goxf-server 保守按 x86：A1 不接
d.MY_CAPS, d.CLAIM_DELAY, d.LABEL = SC, 60, "goxf-server"
print("延迟认领与 no_reassign 通过")

# run_one：按能力接时带上任务的全部标签
import types
regs = []
class FakeP:
    pid = 0
    def wait(self, timeout=None): return 0
d.jitconfig = lambda repo, name, labels: regs.append(labels) or "CFG"
d.JOBS = tempfile.mkdtemp(); d.ARCH = "x64"
d.subprocess = types.SimpleNamespace(run=lambda *a, **k: None, Popen=lambda *a, **k: FakeP(), TimeoutExpired=Exception)
d.run_one("r", 88, ("any", ("self-hosted", "goxf-any", "Linux", "light")))
assert regs[-1] == ["self-hosted", "linux", "x64", "goxf-any", "light"], regs
d.run_one("r", 89, ("any", ("self-hosted", "goxf-a1")))
assert regs[-1] == ["self-hosted", "linux", "x64", "goxf-a1"]
print("编译机标签 通过")

# ---- 重复认领兜底：没接到活的编译机 3 分钟后注销 ----
T0 = 1_800_000_000
clock, st, calls, killed, logs = [T0], {}, [], [], []
busy = {"v": False}
def api(m, path, body=None):
    calls.append((m, path))
    if "/actions/jobs/" in path: return st[int(path.rsplit("/", 1)[1])]
    if m == "GET": return {"runners": [{"id": 5, "name": "server-r-1"}, {"id": 6, "name": "a1-r-1"}]}
    return {}
class P:
    pid = 0
    def poll(self): return None
r = reap.Reaper(api, "O", lambda *a: logs.append(" ".join(map(str, a))), now=lambda: clock[0],
                kill=lambda p, dd: killed.append(dd) or 2, busy=lambda p, dd: busy["v"])
st[1] = {"status": "in_progress", "runner_name": "a1-r-1"}     # 被 A1 的编译机接走
r.add(1, "r", "server-r-1", P(), "/j/1")
clock[0] += reap.INTERVAL; r.step()
assert killed == []                                            # 起来才 2 分钟：再等等
busy["v"] = True; clock[0] += reap.INTERVAL; r.step()
assert killed == []                                            # 本机编译机有 Runner.Worker（接了别的同标签任务）：不动
busy["v"] = False; clock[0] += reap.INTERVAL; r.step()
assert killed == ["/j/1"] and r.reaped(1) and ("DELETE", "/repos/O/r/actions/runners/5") in calls
assert ("DELETE", "/repos/O/r/actions/runners/6") not in calls and "没接到活" in logs[-1] and "被别的编译机接走" in logs[-1]
st[2] = {"status": "queued", "runner_name": None}              # 还在排队：可能马上派给本机，不动
r.add(2, "r", "server-r-2", P(), "/j/2")
clock[0] += reap.IDLE + reap.INTERVAL; r.step(); assert killed == ["/j/1"]
st[2] = {"status": "completed", "conclusion": "cancelled", "runner_name": None, "completed_at": None}   # 没人跑就结束了
clock[0] += reap.INTERVAL; r.step()
assert killed == ["/j/1", "/j/2"] and "已结束" in logs[-1]
st[3] = {"status": "waiting", "runner_name": None}             # 等审批之类：不算被接走
r.add(3, "r", "server-r-3", P(), "/j/3")
clock[0] += reap.IDLE + reap.INTERVAL; r.step(); assert len(killed) == 2
# has_worker 只看进程名（/proc/<pid>/comm），不读命令行
assert reap.has_worker(types.SimpleNamespace(pid=1), "/j", comm=lambda p: "Runner.Worker" if p == 3 else "x", tree_of=lambda p, dd: {1, 2, 3})
assert not reap.has_worker(types.SimpleNamespace(pid=1), "/j", comm=lambda p: "Runner.Listener", tree_of=lambda p, dd: {1, 2})
print("重复认领清理 通过")

# ---- 桥匹配（生产机）：同一套 can_run ----
br = bridgerun.BridgeRunners(dict(CFG, bridge_runners={"prod": {"bridge_url": "x", "key_file": "y"}}),
                             lambda *a: "CFG", lambda *a: None, run=lambda *a: None, machines=M)
assert br.caps["prod"] == {"windows", "x64", "node", "app-dev", "win-dev"}
assert br.wants(["self-hosted", "goxf-any", "windows", "node"], 121) and not br.wants(["self-hosted", "goxf-any", "windows", "docker"], 999)
assert br.wants(["self-hosted", "goxf-win"], 0)                      # goxf-win 马上接
assert not br.wants(["self-hosted", "app-dev"], 60)                  # 开发机的 Windows 任务：不等 grace，按 claim_delay 120
assert br.wants(["self-hosted", "app-dev"], 121) and br.wants(["self-hosted", "goxf-any", "windows"], 121)
assert not br.wants(["self-hosted", "goxf-any", "linux"], 999) and not br.wants(["self-hosted", "goxf-server"], 999)
print("test_any_free 通过")
