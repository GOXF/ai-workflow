"""W15: real local decision process; simulated queue, job writer and termination evidence."""
from dataclasses import asdict, replace
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runnorm.actions import Actions
from runnorm.agent import install
from runnorm.console import overlay
from runnorm.engine import executable, request
from runnorm.execution import Run, Runs
from runnorm.preview import original
from runnorm.store import digest, open_store
from runnorm.tasks import Book
from test_actions_v2 import Stub
from test_tasks_v2 import refused


class Isolated(Stub):
    def __init__(self, folder):
        super().__init__()
        self.binary = install(folder, digest(executable().read_bytes()))
        self.state = "queued"
        self.exited = False
        self.epoch = 0

    def apply(self, key, action):
        if action.kind == "dispatch":
            assert request(self.binary, "identity")["protocol"] == 1
            self.state = "running"
        ack = super().apply(key, action)
        if action.kind == "cancel":
            raise TimeoutError()
        return ack

    def inspect(self, run):
        if self.state == "offline":
            raise OSError()
        if self.state == "missing":
            return {}
        return dict(run=asdict(run), at=101, state=self.state, proof="local-state")

    def stopped(self, run):
        return dict(run=dict(asdict(run), generation=run.generation+self.epoch),
                    exited=self.exited, proof="exit")


def demo(tmp):
    path = tmp / "execution.db"
    db = open_store(path)
    tickets = {}
    primary = [True]
    port = Isolated(tmp / "local-only")

    def controller():
        allowed = lambda a, p, op: a == "alice" and p == "a"
        return Runs(Book(db), Actions(db, tickets.get, allowed, lambda: 101), lambda: primary[0])

    ctl = controller()
    item = ctl.book.ingest("a", "new", "issue:7", "test")

    def move(item, action, event, **kw):
        return ctl.book.apply("a", item["id"], event, item["rev"], action, "alice",
                              item["state"]["generation"], 100, **kw)

    item = move(item, "claim", "c1", until=500)
    first = Run.from_claim(item, 1, "demo")
    url = "https://github.com/example/a/actions/runs/20/job/"
    refused(ctl.register, first, "https://outside.invalid/job/1", 50)
    ctl.register(first, url+"1", 50, 200)
    for kind in ("dispatch", "cancel", "comment"):
        tickets[kind] = dict(first.action(kind).expected("alice"), expires=4102444800)
    primary[0] = False
    assert ctl.execute(first, "dispatch", "dispatch", port) == "denied"
    primary[0] = True
    assert ctl.execute(first, "dispatch", "dispatch", port) == "confirmed"
    db.close()
    db = open_store(path)
    ctl = controller()
    assert ctl.execute(first, "dispatch", "dispatch", port) == "confirmed"
    assert len(port.calls) == 1
    for state in ["missing", "offline"]:
        port.state = state
        assert not ctl.observe(first, port) and not ctl.release(first, port)
    refused(ctl.execute, replace(first, generation=5), "cancel", "cancel", port)
    port.state = "running"
    assert ctl.execute(first, "cancel", "cancel", port) == "confirmed"
    assert not ctl.release(first, port)  # cancel accepted does not imply that the process exited
    assert ctl.execute(first, "cancel", "cancel", port) == "confirmed"
    port.state = "cancelled"
    assert ctl.execute(first, "comment", "comment", port) == "confirmed"
    assert ctl.execute(first, "comment", "comment", port) == "confirmed"
    assert [k for _, k in port.calls] == ["dispatch", "cancel", "comment"]
    assert not ctl.release(first, port)
    port.exited = True
    port.epoch = 1
    assert not ctl.release(first, port)
    port.epoch = 0
    assert ctl.release(first, port) and not ctl.release(first, port)
    item = move(move(item, "release", "r1"), "claim", "c2", until=500)
    second = Run.from_claim(item, 2, "demo")
    ctl.register(second, url+"2", 95)
    assert second.attempt == 2
    assert not ctl.release(first, port) and ctl.record(second)["state"] == "queued"
    assert ctl.execute(second, "cancel", "cancel", port) == "denied"
    assert not ctl.view("other")
    page = overlay(original(), runs=ctl.view("a"))
    assert 'id="cilive"' in page and "尝试 2" in page and "未核实" in page and "已释放" in page
    # Each ticket is still valid, but the action is no longer appropriate when it returns.
    for kind in ("dispatch", "cancel"):
        port.state = "queued" if kind == "dispatch" else "running"
        reads = []

        def changed(ticket):
            reads.append(ticket)
            if len(reads) == 2:
                if kind == "dispatch":
                    primary[0] = False
                else:
                    port.state = "success"
            return dict(second.action(kind).expected("alice"), expires=4102444800)

        ctl.actions.reader = changed
        assert ctl.execute(second, kind, "fresh", port) == "blocked"
        assert len(reads) == 2 and len(port.calls) == 3
        primary[0] = True
    assert ctl.record(second)["state"] == "success"
    assert "success" in overlay(original(), runs=ctl.view("a"))
    db.close()
    print("W15: one local launch, timeout + restart, one cancel/comment, old epoch fenced, #199 job evidence")


if __name__ == "__main__":
    with TemporaryDirectory() as td:
        demo(Path(td))
