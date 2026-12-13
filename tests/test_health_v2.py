"""D01–D06, A11: signals come from distinct sources, including a separate process."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runnorm.console import overlay
from runnorm.health import Monitor
from runnorm.preview import original
from runnorm.scheduling import Shadow, collect
from runnorm.store import encode, open_store
from test_scheduling_v2 import SNAP, PROBE, NOW, MACHINE, POLICY
from test_tasks_v2 import refused


def signals(now):
    return dict(heartbeat=now, executor=now, progress=now-901, pressure=False, computing=False, changed=True)


def sample(db):
    monitor = Monitor(db)
    base = dict(at=NOW, sched=dict(at=NOW))
    return [monitor.check("a", "loop", dict(base, sched=dict(at=NOW-181)), signals(NOW), NOW),
            monitor.check("a", "approval", base, dict(signals(NOW), approval="PR 12", remind=NOW+60), NOW),
            monitor.check("a", "old", dict(base, at=NOW-301), signals(NOW), NOW)]


def exercise(tmp):
    db = open_store(tmp / "monitor.db")
    monitor = Monitor(db)
    loop, wait, stale = sample(db)
    assert loop["alert"] and loop["reason"] == "loop" and loop["heartbeat"] == NOW and loop["limit"] == 0
    assert not wait["alert"] and wait["reason"] == "approval" and wait["next"] == NOW+60
    assert stale["reason"] == "stale" and stale["limit"] == 0
    assert sample(db) == [loop, wait, stale]
    page = overlay(original(), health=[loop, wait, stale])
    for label in ("调度主循环停摆", "采集已过期", "等待审批", "PR 12", "下次检查"):
        assert label in page
    assert db.execute("SELECT count(*) FROM alarms").fetchone()[0] == 1

    def observe(name, delta=0, **kw):
        now = NOW + delta
        return monitor.check("a", name, dict(at=now, sched=dict(at=now)), dict(signals(now), **kw), now, 3)

    assert observe("silent", computing=True)["reason"] == "computing"
    assert observe("dependency", dependency="upstream")["reason"] == "dependency"
    assert observe("slow")["reason"] == "stalled"
    assert observe("unknown", progress=None)["reason"] == "unknown"
    assert observe("future", executor=NOW+1)["limit"] == 0
    lost = observe("offline", executor=NOW-181)
    assert lost["reason"] == "lost" and lost["isolated"]
    assert observe("offline", 60, fenced=True)["reason"] == "quarantine"
    assert observe("offline", 180, fenced=True, reconciled=True, computing=True)["limit"] == 1
    pressure = observe("ci", pressure=True)
    assert pressure["reason"] == "pressure" and pressure["limit"] == 0
    snap = collect(SNAP, {"ci": dict(PROBE, health=pressure)})
    assert not Shadow(db).compare(snap, [MACHINE], {"a": POLICY}, NOW)["choices"][0]["suggested"]
    assert observe("ci", 5, computing=True)["limit"] == 0
    assert observe("ci", 60, computing=True)["limit"] == 1
    assert observe("ci", 180, computing=True)["limit"] == 2
    assert observe("ci", 300, computing=True)["limit"] == 3
    refused(observe, "ci", 10)
    assert db.execute("SELECT count(*) FROM alarms WHERE cleared IS NOT NULL").fetchone()[0] >= 2
    db.close()

    now = int(time.time())
    payload = dict(project="a", worker="local", ci=dict(at=now, sched=dict(at=now-600)), signals=signals(now))
    proc = subprocess.run([sys.executable, "-B", "-m", "runnorm.health", str(tmp / "separate.db")],
                          cwd=ROOT, input=encode(payload).encode(), capture_output=True, timeout=60)
    assert proc.returncode == 1 and json.loads(proc.stdout)["reason"] == "loop", proc.stderr
    print("W16: separate monitor; D01–D06 + stale + A11; zero termination; pressure recovery 0/1/2/3")


if __name__ == "__main__":
    with TemporaryDirectory() as td:
        exercise(Path(td))
