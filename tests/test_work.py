"""W05 #178: real storage, operation clock and Rust decisions; fake delivery only."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import shutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runnorm.releases import Releases, catalog
from runnorm.store import open_store
from runnorm.work import Work


class Port:
    def __init__(self):
        self.sent = []
        self.receipts = {}
        self.drop = False

    def lookup(self, key):
        return self.receipts.get(key, "absent")

    def send(self, key):
        self.sent.append(key)
        self.receipts[key] = "delivered"
        if self.drop:
            raise TimeoutError
        return "delivered"


def exercise(tmp):
    root = tmp / "rules"
    for path in catalog.BY_PATH:
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / path, root / path)
    db = open_store(tmp / "run.db")
    rules = Releases(db)
    rules.publish(root, 1)
    for ep in ("agent", "backup", "closed"):
        rules.register(ep, "p", "chat" if ep == "closed" else "managed")
        rules.assign(ep, "t", ["workflow"], "running")
        if ep != "closed":
            rules.sync(ep, 0)
            rules.acknowledge(ep, 1, "loaded", 1)
            rules.acknowledge(ep, 1, "verified", 2)
    work = Work(rules)
    original = work.start("p", "t", "agent", "a", 0, "local")
    v = work.current("p", "t")
    old = ("p", "t", "a", original, v)
    port = Port()
    assert work.tick(*old, 29*60)["due"] == []
    assert work.tick(*old, 30*60)["due"] == [1800]
    assert work.tick(*old, 30*60)["due"] == []
    port.drop = True
    assert work.deliver(*old, 1800, 1800, port) == "unknown"
    port.receipts[("expiry", "p", "t")] = "scheduled"
    port.receipts[("personal", "p", "t")] = "scheduled"
    db.close()
    db = open_store(tmp / "run.db")
    rules = Releases(db)
    work = Work(rules)
    new = work.take("p", "t", "a", original, "b", "backup")
    active = ("p", "t", "b", new, v)
    assert work.tick(*old, 3600)["state"] == "stale-owner"
    assert work.deliver(*active, 3600, 1800, port) == "delivered"
    assert work.tick(*active, 3600)["due"] == [3600]
    assert work.tick(*active, 3600)["due"] == []
    port.drop = False
    assert work.deliver(*old, 3600, 3600, port) == "stale-owner"
    assert work.deliver(*active, 3600, 3600, port) == "delivered"
    assert len(port.sent) == 2
    work.finish("p", "t", "b", new)
    assert work.tick(*active, 61*60)["state"] == "stopped"
    assert work.tick(*active, 90*60)["due"] == []
    assert all(port.receipts[(kind, "p", "t")] == "scheduled" for kind in ("expiry", "personal"))
    assert list(db.execute("SELECT due FROM reports WHERE state!='delivered'")) == []
    second = work.start("p", "t", "agent", "c", 60*100)
    no_channel = ("p", "t", "c", second, v)
    assert work.tick(*no_channel, 60*130)["state"] == "unarranged"
    (root / "docs/diagrams.md").write_bytes(b"new unrelated text")
    rules.publish(root, 2)
    assert work.check(*no_channel, 8000, True)["ok"]
    (root / "WORKFLOW.md").write_bytes(b"new mandatory rule")
    rules.publish(root, 3)
    assert work.check(*no_channel, 8100, True)["reason"] == "stale-rules"
    assert work.check(*no_channel[:-1], work.current("p", "t"), 8101, True)["reason"] == "unverified"
    rules.revoke("agent")
    assert work.check(*no_channel, 8102, True)["reason"] == "revoked"
    work.finish("p", "t", "c", second)
    chat = work.start("p", "t", "closed", "chat", 8300)
    identity = ("p", "t", "chat", chat)
    assert work.check(*identity, v, 8310)["reason"] == "stale-rules"
    now = work.current("p", "t")
    checked = work.check(*identity, now, 8320)
    assert checked["ok"] and checked["loaded"] is None
    assert work.check(*identity, now, 8321, True)["reason"] == "manual-only"
    rules.disable_rule("workflow")
    assert work.check(*identity, now, 8322)["reason"] == "revoked"
    assert db.execute("SELECT count(*) FROM gates").fetchone()[0] > 10
    db.close()
    print("U03/U04/U05: 29=0 30=1 60=2 61=stop 90=2; restart/takeover, unarranged, revoked, manual-only")


if __name__ == "__main__":
    with TemporaryDirectory() as td:
        exercise(Path(td))
