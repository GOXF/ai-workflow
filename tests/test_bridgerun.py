"""bridgerun：生产机等只有桥的 Windows 机器，80% 门槛、能接什么接什么（2026-12-13）。"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bin", "ci"))
import bridgerun as b

assert b.accepts(["self-hosted", "goxf-win"])
assert b.accepts(["self-hosted", "Windows", "X64"])
assert not b.accepts(["self-hosted", "goxf-a1"])            # Linux 任务不接
assert not b.accepts(["windows-latest"])                     # GitHub 自带机器的不接
assert not b.accepts(["self-hosted", "windows", "douyin-dev"])            # 开发机的任务：开发机在忙且没超时不抢
assert b.accepts(["self-hosted", "windows", "douyin-dev"], "douyin-dev", True)
assert not b.accepts(["self-hosted", "linux", "douyin-dev"], "douyin-dev", True)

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
cfg = {"bridge_runners": {"prod": {"bridge_url": "x", "key_file": "y", "max": 2}}}
q = [("2026-12-13T01:00:00Z", "GoPlus", 7, ["self-hosted", "goxf-win"]), ("2026-12-13T00:00:00Z", "DeskBox", 5, ["self-hosted", "windows"])]
br = b.BridgeRunners(cfg, lambda *a: jits.append(a) or "CFG", lambda *a: None, fake("CPU=20\nMEM=50\nRUNNERS=0\nREADY=1"))
assert br.step(q, [7, 5]) == [(5, "prod")]                  # 先排先接，一轮一个
assert jits[0][2][:4] == ["self-hosted", "Windows", "X64", "goxf-win"]
assert br.step(q, [7, 5]) == [(7, "prod")]                  # 已交出的不重发
br = b.BridgeRunners(cfg, lambda *a: "CFG", lambda *a: None, fake("CPU=85\nMEM=50\nRUNNERS=0\nREADY=1"))
assert br.step(q, [7, 5]) == []                             # 过门槛不接
br = b.BridgeRunners(cfg, lambda *a: "CFG", lambda *a: None, fake("CPU=10\nMEM=10\nRUNNERS=2\nREADY=1"))
assert br.step(q, [7, 5]) == []                             # 到 max 不接
assert "'--jitconfig','CFG'" in b.start_cmd("D:\\aiw-ci", 5, "CFG") and "BelowNormal" in b.start_cmd("D:\\aiw-ci", 5, "CFG")
print("test_bridgerun 通过")
