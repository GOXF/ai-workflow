"""W14: the inputs are #199-shaped, no API, daemon or runner writes."""
from concurrent.futures import ThreadPoolExecutor
from collections import deque
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runnorm.console import overlay
from runnorm.preview import original
from runnorm.scheduling import Shadow, collect, fair, metrics
from runnorm.store import open_store

NOW = 1767403800
POLICY = dict(memory=3, peak=1, reserve=2, disk=2, tmp=1)
MACHINE = dict(name="ci", os="linux", arch="x64", projects=["a", "b"], kind="ci", max_heavy=2)
PROBE = dict(name="ci", ONLINE=1, CORES=8, LOAD=2, MEM=8, DISK=4, TMP=2,
             BUSY=0, ARCH="x86_64", at=NOW, source="agent")
JOB = dict(repo="a", created=NOW-60, private=True, status="queued",
           labels=["self-hosted", "goxf-any", "linux"], url="https://example.invalid/a/actions/runs/21/job/41")
SNAP = dict(jobs=[JOB], machines=[dict(name="ci", ok=True)], at=NOW, repos=["a"], err="")


def sample(db, now=NOW):
    other = dict(MACHINE, name="second", kind="server")
    snap = collect(dict(SNAP, machines=SNAP["machines"] + [dict(name="second", ok=True)], at=now),
                   {"ci": dict(PROBE, MEM=3, at=now), "second": dict(PROBE, name="second", at=now)})
    return Shadow(db).compare(snap, [MACHINE, other], {"a": POLICY}, now, {("a", 41): "second"})


def scenarios(tmp):
    db = open_store(tmp / "sched.db")
    shadow = Shadow(db)
    view = sample(db)
    item = view["choices"][0]
    assert (item["current"], item["suggested"], item["actual"]) == ("ci", "second", "second")
    assert item["page"] == ["ci", "second"] and "内存" in item["reasons"]["ci"]
    html = overlay(original(), shadow=view)
    assert html.count('id="rn-shadow"') == 1 and 'id="cilive"' in html and "只读模拟" in html
    assert shadow.release("a", 41, 1)
    policies = {"a": POLICY, "b": POLICY}

    def compare(changes=None, machine=None, job=None, raw=None, at=NOW):
        snap = collect(dict(SNAP, jobs=[dict(JOB, **(job or {}))], **(raw or {})),
                       {"ci": dict(PROBE, **(changes or {}))})
        return shadow.compare(snap, [dict(MACHINE, **(machine or {}))], policies, at)

    for changes in [dict(MEM=5), dict(BUSY=1, MEM=5), dict(TMP=0), dict(LOAD=8), dict(ONLINE=0),
                    *[{field: None} for field in ("MEM", "BUSY", "CORES", "LOAD", "TMP", "DISK")]]:
        row = compare(changes)["choices"][0]
        assert row["suggested"] is None, changes
    for machine in [dict(enabled=False), dict(mem_per_heavy=6), dict(projects=["b"]), dict(paid=True)]:
        assert compare(machine=machine)["choices"][0]["suggested"] is None
    for job in [dict(mem=6), dict(tmp=3), dict(disk=5), dict(arch="arm64"), dict(os="windows"),
                dict(labels=["self-hosted", "windows"])]:
        assert compare(job=job)["choices"][0]["suggested"] is None
    assert not compare({"MEM": "8"})["choices"][0]["suggested"]
    assert compare(job={"mem": -1})["state"] == "unknown"
    assert compare({"BUSY": 1})["choices"][0]["suggested"] == "ci"
    assert shadow.release("a", 41, 2)
    for raw in [dict(err="limited"), dict(at=NOW-301), dict(at=NOW+1), dict(machines=[]), dict(repos=[])]:
        result = compare(raw=raw)
        assert result["state"] == "unknown" or result["choices"][0]["reason"] == "项目或采集未知"
    assert compare(dict(at=NOW-305))["state"] == "unknown"
    assert compare(job=dict(url="", id=None))["state"] == "unknown"
    # Multiple projects share the same machine, a partial update never supplies cancellation authority.
    assert compare()["choices"][0]["generation"] == 3
    assert compare()["choices"][0]["reason"] == "已有预留"
    assert not compare(job=dict(id=42))["choices"][0]["suggested"]
    assert compare(at=NOW+60)["choices"][0]["generation"] == 4
    assert not shadow.release("a", 41, 3) and shadow.release("a", 41, 4)
    assert [j["id"] for j in fair([dict(JOB, id=1), dict(JOB, id=2), dict(JOB, repo="b", id=3)])] == [1, 3, 2]
    db.close()
    # Two independent connections race for the same job, not two claims per machine.
    def compete(i):
        local = open_store(tmp / "sched.db")
        try:
            return sample(local)["choices"][0]
        finally:
            local.close()
    with ThreadPoolExecutor(2) as workers:
        claims = list(workers.map(compete, range(2)))
    assert sum(bool(c.get("suggested")) for c in claims) == 1


def replay(tmp):
    # Each slot is one minute. Failed assignments cost a minute and retry on the next slot.
    # Oracle is the trace's known 6 GiB total peak, not the simulator's own allow flag.
    side = {"current": [], "suggested": []}
    db = open_store(tmp / "trace.db")
    rows = []
    trace = (3, 4, 8, 7, 8, 5, 6, 9, 8, 7, 6, 8)
    for i, available in enumerate(trace):
        tick = NOW+i*60
        snap = collect(dict(SNAP, at=tick, jobs=[dict(JOB, id=100+i)]),
                       {"ci": dict(PROBE, at=tick, MEM=available)})
        rows.append(Shadow(db).compare(snap, [MACHINE], {"a": POLICY}, tick)["choices"][0])
    db.close()
    for name, data in side.items():
        queue = deque(range(8))
        for i, (row, available) in enumerate(zip(rows, trace, strict=True)):
            if not queue or not row[name]:
                continue
            wrong = available < 6
            data.append(dict(done=not wrong, cost=2, wrong=wrong, wait=i*60))
            if not wrong:
                queue.popleft()
        assert not queue
        side[name] = metrics(data, len(rows)*60, len(queue))
    assert side["current"]["wrong"] == 3 and side["suggested"]["wrong"] == 0
    assert side["current"]["cost"] > side["suggested"]["cost"]
    assert side["current"]["p95"] == side["suggested"]["p95"]
    assert metrics([dict(done=True, wait=1, wrong=False)], 1)["cost"] is None
    return side


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        scenarios(Path(folder))
        print("W14: original / shadow, 12 simulated minutes, cost units:", json.dumps(replay(Path(folder))))
