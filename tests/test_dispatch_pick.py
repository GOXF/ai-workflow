"""调度按谁空谁跑接走任务（#134）离线测试：python3 tests/test_dispatch_pick.py（不连机器、不连 GitHub）"""
import importlib.util, json, os, sys, tempfile, time
ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "bin", "ci"))
import pickwatch

cfg = tempfile.mktemp()
json.dump([{"name": "dev-1", "kind": "dev", "os": "linux", "labels": ["app-dev"], "max_heavy": 1},
           {"name": "a1", "kind": "ci", "labels": ["goxf-a1"], "max_heavy": 3},
           {"name": "amd", "kind": "server", "can_run": False, "labels": ["goxf-amd"]}], open(cfg, "w"))
state = {"dev-1": {"ONLINE": 1, "BUSY": 0, "CORES": 8, "LOAD": 1}, "a1": {"ONLINE": 1, "BUSY": 0}}
calls = []
def probe(m):
    calls.append(m["name"]); return dict(state[m["name"]])
clock = [1000.0]
pw = pickwatch.PickWatch(cfg, probe=probe, now=lambda: clock[0])

assert pw.busy("app-dev") is False                    # 空闲：不接
assert pw.busy("nope") is None and pw.busy("goxf-amd") is None   # 清单没有 / 规则禁止连：说不准
assert pw.take("app-dev", True, 999, 120) is True      # 机器空闲但编译机离线（旧判断成立）：仍接走（#136）
assert pw.take("app-dev", False, 999, 120) is False    # 空闲且编译机在：不抢
state["dev-1"]["BUSY"] = 1
assert pw.busy("app-dev") is False and calls.count("dev-1") == 1   # 60 秒内用缓存，不重复连
clock[0] += 61
assert pw.busy("app-dev") is True and calls.count("dev-1") == 2    # 忙：可接
assert pw.take("app-dev", False, 100, 120) is False    # 排队没超 2 分钟：先不接
assert pw.take("app-dev", False, 121, 120) is True
state["a1"] = {"ONLINE": 0}
assert pw.take("goxf-a1", False, 200, 120) is True     # 连不上：接
assert pw.take("nope", True, 0, 120) is True and pw.take("nope", False, 999, 120) is False   # 退回旧判断
assert pickwatch.PickWatch(cfg, probe=probe, enabled=False).busy("app-dev") is None   # 副编译机不判断

# 接进 dispatch.classify
spec = importlib.util.spec_from_file_location("d", os.path.join(ROOT, "bin", "ci", "dispatch.py"))
d = importlib.util.module_from_spec(spec); spec.loader.exec_module(d)
d.ALERTS = tempfile.mktemp()
d.DEV_RUNNERS = {"app": {"label": "app-dev", "reassign": True}, "win": "app-dev"}
d.PW = pw
old = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 300))
new = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 10))
w = d.DevWatch()
state["dev-1"] = {"ONLINE": 1, "BUSY": 1}; clock[0] += 61
assert d.classify("app", {"id": 1, "labels": ["self-hosted", "app-dev"], "created_at": old}, w) == ("dev", ("self-hosted", "app-dev"))
assert d.classify("app", {"id": 2, "labels": ["self-hosted", "app-dev"], "created_at": new}, w) is None
assert d.classify("win", {"id": 3, "labels": ["self-hosted", "app-dev"], "created_at": old}, w) is None   # 没写 reassign 不接
assert d.classify("app", {"id": 4, "labels": ["self-hosted", "Windows", "app-dev"], "created_at": old}, w) is None
state["dev-1"] = {"ONLINE": 1, "BUSY": 0}; clock[0] += 61
assert d.classify("app", {"id": 5, "labels": ["self-hosted", "app-dev"], "created_at": old}, w) is None   # 空闲不抢
print("test_dispatch_pick 通过")
