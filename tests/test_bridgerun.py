"""bridgerun：生产机等只有桥的 Windows 机器，80% 门槛、能接什么接什么（2026-12-13）。"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bin", "ci"))
import bridgerun as b

C = {"windows", "x64", "douyin-dev"}
L = b.caps.label_map({"dev_runners": {"douyin": "douyin-dev"}})
assert b.accepts(["self-hosted", "goxf-win"], C)                       # goxf-win：马上接
assert not b.accepts(["self-hosted", "Windows", "X64"], C, 30)          # 其余排队没超 claim_delay：先留给风险低的
assert b.accepts(["self-hosted", "Windows", "X64"], C, 121)
assert not b.accepts(["self-hosted", "goxf-a1"], C, 999)               # Linux 任务不接
assert not b.accepts(["windows-latest"], C, 999)                        # GitHub 自带机器的不接
assert not b.accepts(["self-hosted", "goxf-any"], C, 999)               # 没写系统：不接
assert b.accepts(["self-hosted", "goxf-any", "windows"], C, 121)
assert not b.accepts(["self-hosted", "windows", "douyin-dev"], C, 60, lmap=L)   # 开发机的任务：没超 claim_delay 不抢
assert b.accepts(["self-hosted", "windows", "douyin-dev"], C, 121, lmap=L)
assert b.accepts(["self-hosted", "douyin-dev"], C, 121, lmap=L)          # 开发机标签按 Windows 算
assert not b.accepts(["self-hosted", "linux", "douyin-dev"], C, 999, lmap=L)
assert not b.accepts(["self-hosted", "windows", "docker"], C, 999)      # 机器没声明的工具不接
assert b.accepts(["self-hosted", "windows", "docker"], C | {"docker"}, 999)
assert not b.accepts(["self-hosted", "windows"], C, 121, delay=300)     # 机器配置 claim_delay 可改

assert b.gate_ok({"READY": 1, "CPU": 30, "MEM": 60}, 80)
assert not b.gate_ok({"READY": 1, "CPU": 80, "MEM": 10}, 80)
assert not b.gate_ok({"READY": 1, "CPU": 10, "MEM": 85}, 80)
assert not b.gate_ok({"READY": 0, "CPU": 10, "MEM": 10}, 80)
assert not b.gate_ok({}, 80)

calls = []
def fake(st):
    def run(m, cmd, t):
        calls.append(cmd)
        return st if "CPU=" in cmd else "STARTED=1"
    return run
jits = []
cfg = {"bridge_runners": {"prod": {"bridge_url": "x", "key_file": "y", "max": 2, "peak_cpu_pct": 5, "peak_mem_pct": 8}}}
q = [("2026-12-13T01:00:00Z", "GoPlus", 7, ["self-hosted", "goxf-win"]), ("2026-12-13T00:00:00Z", "DeskBox", 5, ["self-hosted", "windows"])]
machines = [dict(name="prod", kind="prod", os="windows")]
br = b.BridgeRunners(cfg, lambda *a: jits.append(a) or "CFG", lambda *a: None, fake("CPU=20\nMEM=50\nRUNNERS=0\nREADY=1\nBASH=2"), machines=machines)
assert br.step(q, [7, 5]) == [(5, "prod")]                  # 先排先接，一轮一个
assert jits[0][2][:4] == ["self-hosted", "Windows", "X64", "goxf-win"]
assert br.step(q, [7, 5]) == [(7, "prod")]                  # 已交出的不重发
assert br.step(q, [7, 5, 9]) == []                          # 9 没超 claim_delay
assert br.wants(["self-hosted", "goxf-win"], 0) and not br.wants(["self-hosted", "linux"], 999)
br = b.BridgeRunners(cfg, lambda *a: "CFG", lambda *a: None, fake("CPU=85\nMEM=50\nRUNNERS=0\nREADY=1\nBASH=2"), machines=machines)
assert br.step(q, [7, 5]) == []                             # 过门槛不接
br = b.BridgeRunners(cfg, lambda *a: "CFG", lambda *a: None, fake("CPU=10\nMEM=10\nRUNNERS=2\nREADY=1\nBASH=2"), machines=machines)
assert br.step(q, [7, 5]) == []                             # 到 max 不接
assert "'--jitconfig','CFG'" in b.start_cmd("D:\\aiw-ci", 5, "CFG") and "BelowNormal" in b.start_cmd("D:\\aiw-ci", 5, "CFG")
print("test_bridgerun 通过")
_sc = b.start_cmd("D:\\aiw-ci", 5, "CFG")
assert "'PATH='" in _sc and "Git\\bin" in _sc and ".path" not in _sc  # PATH 写进 .env（Windows runner 不读 .path）
assert _sc.index("\\.env") < _sc.index("Add-Content") < _sc.index("Start-Process")  # 先建 .env 再追加 PATH，再起编译机
