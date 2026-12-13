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


def offline(tmp):
    page = tmp / "review.html"
    args = [sys.executable, "-B", "-X", "utf8", "-m", "runnorm", "preview", str(page)]
    proc = subprocess.run(args, cwd=ROOT, capture_output=True, timeout=80)
    assert proc.returncode == 0, proc.stderr
    html = page.read_text(encoding="utf8")
    assert "RunNorm · 有序" in html and "未发布测试版本" in html
    assert b'<meta charset="utf-8">' in page.read_bytes()[:1024]
    for key in ("rn-today", "rn-reflection", "rn-sync", "rn-shadow", "rn-runs", "rn-health"):
        assert html.count(f'id="{key}"') == 1
    assert "connect-src 'none'" in html and "fetch(" not in html and "localStorage" not in html
    assert not re.search(r'<a\b[^>]*\bhref="(?!#)', html)
    assert "上次送达" in html and "复核改进" in html and "demo-ack" not in html
    assert "已采纳 · 查看待办" in html and "推送状态未知" in html and "后台未接入" in html
    assert "<!--A:" not in html and "合成复核" in html and "推送状态" in html
    assert "读取规则原文失败" not in html and "候选" in html
    assert "复核交付 1/1" in html and "封闭端 · 加载未知" in html and "synthetic-handoff" not in html
    assert "离线恢复" in html and "已送达 · 加载未知" in html and "已登记 · 无回执" in html
    result = json.loads(proc.stdout)
    assert result["mode"] == "synthetic" and result["real_notifications"] == 0
    assert result["preview"] == str(page) and result["unauthorized_writes"] == 0
    for command in (args, args[:-1], args[:-1]+[str(tmp/"wrong.txt")], args[:-1]+[str(ROOT/"unexpected.html")]):
        assert subprocess.run(command, cwd=ROOT, capture_output=True, timeout=80).returncode != 0
    assert page.read_text(encoding="utf8") == html and not (tmp/"wrong.txt").exists()
    assert not (ROOT/"unexpected.html").exists()
    trial = tmp / "blind.html"
    proc = subprocess.run(args[:-2]+["trial", str(trial)], cwd=ROOT, capture_output=True, timeout=80)
    assert proc.returncode == 0, proc.stderr
    from runnorm.store import digest
    result = json.loads(proc.stdout)
    assert result["sha256"] == digest(trial.read_bytes()) and result["questions"] == 10
    handout = trial.read_text(encoding="utf8")
    assert result["page"] in handout and "@@DASHBOARD@@" not in handout
    assert "connect-src 'none'" in handout and "fetch(" not in handout and "localStorage" not in handout
    assert handout.count("data-task=") == 10 and 'id=&quot;tasks-data&quot;' in handout
    assert subprocess.run(args[:-2]+["trial", str(trial)], cwd=ROOT, capture_output=True).returncode != 0
    assert result["sha256"] == digest(trial.read_bytes())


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
        offline(Path(folder))
        print("W22: #199 build() with synthetic ports, six projections, offline CLI denies overwrite")
