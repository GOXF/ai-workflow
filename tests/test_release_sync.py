"""#177 | U01/U02/U09: no network, only the two pinned source trees and fake clients."""
from copy import deepcopy
from pathlib import Path
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
import zipfile
import io

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runnorm.releases import Releases, checked, digest, catalog, package
from runnorm.pull import after_pull
from runnorm.store import open_store

HISTORY = ("66be5a1c34fc1222f3ef2144b075284ee4929fb3", "d5e82c2ee4ecfb92d2a3c6cf00a49982c925e1ff")


def rejected(call, *args):
    try:
        call(*args)
    except (ValueError, PermissionError, ConnectionError, LookupError):
        return
    raise AssertionError("unsafe success")


def history(rev, dest):
    s = subprocess.run(["git", "--no-replace-objects", "archive", "--format=zip", rev], cwd=ROOT,
                       env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL=""),
                       capture_output=True, check=True)
    with zipfile.ZipFile(io.BytesIO(s.stdout)) as archive:
        for p in catalog.BY_PATH:
            archive.extract(p, dest)


def exercise(tmp):
    origin, current = tmp / "169", tmp / "170"
    history(HISTORY[0], origin)
    history(HISTORY[1], current)
    ledger = tmp / "state.db"
    db = open_store(ledger)
    app = Releases(db)
    for name, mode in (("online", "managed"), ("travel", "offline"), ("closed", "chat")):
        app.register(name, "demo", mode)
    app.publish(origin, 1)
    app.sync("online", 1)
    app.sync("travel", 1)
    initial = app.read("online", "global-rules")
    for phase in ("queued", "offline", "running"):
        app.assign("online", phase, ["workflow"], phase)
    app.assign("closed", "unrelated", ["ci"], "running")

    def versions():
        return dict(db.execute("SELECT task,required FROM assignments"))
    before = versions()
    app.publish(current, 2)
    assert all(before[k] != v if k != "unrelated" else before[k] == v for k, v in versions().items())
    with patch.dict(os.environ, AIW_RULE_LEDGER=str(ledger)):
        after_pull()
    assert app.sync("online", 2, "push") == []
    assert app.endpoint("online")["loaded"] is None and app.endpoint("online")["verified"] is None
    assert app.read("online", "WORKFLOW.md") == app.read("online", "workflow")
    assert "每 30 分钟" in app.read("online", "GLOBAL-RULES.md")["text"]
    assert initial["fingerprint"] != app.read("online", "global-rules")["fingerprint"]
    import runpy
    mcp = runpy.run_path(str(ROOT / "bin/mcp-rules.py"))
    with patch.dict(os.environ, AIW_RULE_LEDGER=str(ledger), AIW_RULE_ENDPOINT="online"):
        assert mcp["read_rule"]("global-rules") == app.read("online", "global-rules")
        assert mcp["read_rule"]("WORKFLOW.md") == app.read("online", "workflow")
    with patch.dict(os.environ, AIW_RULE_LEDGER=str(ledger), AIW_RULE_ENDPOINT="unknown"):
        rejected(mcp["read_rule"], "workflow")
    rejected(app.sync, "closed", 3)
    rejected(app.read, "closed", "workflow")
    rejected(app.acknowledge, "online", 1, "loaded", 3)
    rejected(app.acknowledge, "online", 2, "verified", 3)
    calls = []

    def consume(files):
        calls.append(len(files))
        return {k: digest(text.encode()) for k, text in files.items()}

    with patch.dict(os.environ, AIW_RULE_LEDGER=str(ledger)):
        after_pull(loaders={"online": consume})
        after_pull(loaders={"online": consume})
    assert calls == [27] and app.endpoint("online")["verified"] == 2
    # Two more versions, one with a transient doc change.
    doc = current / "docs" / "diagrams.md"
    old = doc.read_bytes()
    doc.write_bytes(old + b"\ntransient\n")
    app.publish(current, 3)
    doc.write_bytes(old)
    app.publish(current, 4)
    for bad in (app.get(1), dict(app.get(), entries={}), None):
        rejected(app.sync, "travel", 5, "resume", lambda seq: bad)
    rejected(app.sync, "travel", 5, "resume", lambda seq: (_ for _ in ()).throw(ConnectionError()))
    assert app.endpoint("travel")["received"] == 1
    assert app.read("travel", "global-rules") == initial
    assert set(app.sync("travel", 6, "resume")) == {"global-rules", "workflow", "diagrams"}
    assert app.sync("travel", 7, "poll") == []
    assert db.execute("SELECT COUNT(*) FROM changes WHERE endpoint='travel'").fetchone()[0] == 2
    assert app.read("travel", "workflow")["text"] == (current / "WORKFLOW.md").read_bytes().decode()
    for mutation in ("extra", "path", "visibility", "body"):
        body = deepcopy(app.get())
        row = body["entries"]["workflow"]
        if mutation == "extra":
            body["entries"]["private"] = row
        elif mutation == "body":
            row["text"] = "damaged"
        else:
            row[mutation] = "restricted"
        rejected(checked, body, digest(body))
    (current / "local.md").write_text("private-fixture", encoding="utf-8")
    assert "private-fixture" not in str(package(current, 5))
    rejected(app.read, "travel", "local.md")
    app.disable_rule("lessons")
    app.revoke("travel")
    rejected(app.read, "travel", "workflow")
    rejected(app.restore, 2, 4)
    app.restore(2, 5)
    assert app.get()["applicable"] == app.get(2)["applicable"]
    app.sweep(8)
    rejected(app.read, "online", "lessons")
    rejected(app.sync, "travel", 9)
    for name, key in (("travel", "workflow"), ("online", "lessons")):
        with patch.dict(os.environ, AIW_RULE_LEDGER=str(ledger), AIW_RULE_ENDPOINT=name):
            rejected(mcp["read_rule"], key)
    db.close()
    print("U01/U02/U09: 169→170, catch-up 1→4, duplicate=0, corrupt rejected, rollback=5, revoked denied")


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        exercise(Path(folder))
