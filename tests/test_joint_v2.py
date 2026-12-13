"""W22: original #199 parser and templates, unmodified user data, isolated locks."""
from contextlib import closing
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "baseline")]
from inventory import snapshot, CONSOLE
from units import audit
from runnorm.console import overlay
from runnorm.demo import DAY, PROJECT, TITLE, replay
from runnorm.http import adapt_refresh
from runnorm.preview import original
from runnorm.reminders import Reminders
from runnorm.store import open_store
from runnorm.tasks import Book
from runnorm.today import draft
from test_tasks_v2 import refused


def exercise(tmp):
    with snapshot(CONSOLE) as archive:
        path = archive.extract("console/src/todo_close.py", tmp)
        parser = runpy.run_path(path)["keywords"]
        raw = archive.read("console/src/refresh.py").decode()
        refused(adapt_refresh, adapt_refresh(raw))
        refused(adapt_refresh, raw.replace("--force", "--different"))
    db_path = tmp / "joint.db"
    report = replay(db_path, parser)
    assert report == dict(mode="synthetic", original_tasks=1, manual_preserved=True, old_time_sent=0,
                          delayed_sent=1, receipt_reads=1, no_channel="unarranged", after_done_sent=0,
                          tomorrow=1, authorized_evidence=True, unauthorized_writes=0, real_notifications=0)
    refused(replay, db_path)
    with closing(open_store(db_path)) as db:
        book = Book(db)
        view = draft(book, Reminders(book), {PROJECT}, DAY, 60, {}, 1767403800)
        assert len(view["rows"]) == 2
        html = overlay(original(view), today=view)
        assert all(label in html for label in ("示例资源", "合成日程", "合成复核"))
        data = json.loads(re.search(r'<script id="tasks-data" type="application/json">(.*?)</script>', html, re.S)[1])
        row, = [r for r in data["tasks"] if r["id"] == "old-7"]
        assert (row["text"], row["q"], row["auto"], row["due"], row["fin"]) == (TITLE, 2, "手工", DAY, "已完成")
        assert {r[0] for r in db.execute("SELECT status FROM slots")} == {"cancelled", "delivered"}
        assert db.execute("SELECT count(*) FROM effects WHERE status='confirmed'").fetchone()[0] == 1
    units = audit()
    assert units["restored"] == 15 and all(u["loaded"] is u["active"] is None for u in units["units"])
    if sys.platform == "linux":
        import fcntl
        lock = tmp / "isolated.lock"
        cmd = [sys.executable, "-I", "-c", "import fcntl,sys; f=open(sys.argv[1],'a'); "
               "fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)", str(lock)]
        with lock.open("a") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            denied = subprocess.run(cmd, capture_output=True, timeout=30)
            assert denied.returncode != 0 and b"BlockingIOError" in denied.stderr
        subprocess.run(cmd, check=True, timeout=30)
        print("Linux flock: second process blocked; acquired after release")
    print("W22: 1 commitment; 0/1/0 sent; 1 recovery read; 1 adoption; 9 services + 6 timers restored; live unknown")


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        exercise(Path(folder))
