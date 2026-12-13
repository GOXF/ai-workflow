"""W09: candidate plans never become task source or a side effect."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from test_tasks_v2 import refused
from runnorm.console import overlay
from runnorm.preview import original
from runnorm.reminders import Reminders
from runnorm.store import open_store
from runnorm.tasks import Book
from runnorm.today import confirm, draft, evidence_link, panel, join_items

TODAY, NOW = "2026-01-03", 1767403800


def sample(tmp):
    db = open_store(tmp / "day.db")
    book = Book(db)
    reminders = Reminders(book)
    facts = {}
    cases = [
        ("确认本次上线范围", "等待负责人确认", "产品"),
        ("核对回写凭证", "等待核销凭证", "交付"),
        ("恢复工作流同步", "服务加载失败", "平台"),
        ("确认构建队列", "预留容量不足", "编译"),
        ("补充发布检查", "必跑检查缺失", "质量"),
        ("接管离线任务", "执行端未连接", "交付"),
        ("复核来源修订", "上游版本变化", "产品"),
        ("检查构建记录", "作业尚未结束", "编译"),
        ("复核提醒时点", "发送结果未知", "平台"),
        ("验收修复候选", "等待独立复核", "质量"),
    ]
    for i, (title, why, owner) in enumerate(cases):
        p = "有序" if i % 2 == 0 else "协作"
        fields = dict(q=1+(i % 4), group="人工", order=i, owner=owner, minutes=15+i, priority=i%3+1,
                      plan="2026-01-02" if not i else TODAY, due="2026-01-03" if i<3 else "2026-01-08",
                      confirmed=not i, evidence=f"凭据 {100+i}", commitment=f"需求 {20+i}")
        task = book.ingest(p, str(i), f"tracker:{i}", title, fields=fields)["id"]
        facts[p, task] = dict(waiting=why, progress="已提交核验", needs_me=True, at=NOW-60,
                              link=f"https://github.com/example/project/actions/runs/{100+i}",
                              resource="构建队列", check="待核", pr=f"PR {30+i}", receipt="已接收")
        if not i:
            reminders.schedule(p, task, "manual", "2026-01-03T12:30", "Asia/Shanghai", channel="合成通道")
    return db, book, reminders, facts


def planning(tmp):
    from contextlib import closing
    with closing(open_store(tmp / "manual.db")) as db:
        book = Book(db)
        rem = Reminders(book)
        auto = book.ingest("p", "a", "todo:1", "自动建议", fields=dict(minutes=20, priority=1))["id"]
        fixed = book.ingest("p", "b", "todo:2", "已确认安排",
                            fields=dict(plan=TODAY, confirmed=True, minutes=45, priority=3))["id"]
        manual = book.ingest("p", "c", "todo:3", "手工延期",
                             fields=dict(plan=TODAY, deferral="本人指定", minutes=5))["id"]
        facts = {("p", task): dict(at=NOW) for task in (auto, fixed, manual)}
        facts["p", manual]["waiting"] = "先核对"

        def plan(capacity):
            return draft(book, rem, {"p"}, TODAY, capacity, facts, NOW)

        view = plan(60)
        rows = {r["id"]: r for r in view["rows"]}
        assert rows[fixed]["suggest"] == rows[manual]["suggest"] == TODAY
        assert rows[auto]["suggest"] == "2026-01-04" and view["left"] == 10
        assert plan(30)["left"] == -20 and "超出 20 分钟" in panel(plan(30))
        assert all(r["suggest"] == TODAY for r in plan(70)["rows"])
        refused(confirm, book, rows[fixed], "planner", NOW, "", 1, "empty", "reason")
        refused(confirm, book, rows[fixed], "planner", NOW, "2026-01-05", True, "bool", "reason")
        assert book.get("p", fixed)["rev"] == 1
        k = "p", fixed, "review"
        rem.schedule(*k, "2026-01-03T09:30", "Asia/Shanghai", "daily", "local")
        slot = rem.queue(*k, NOW)["slot"]
        assert rem.reserve(slot, NOW)
        rem.confirm(slot, "local-receipt-raw", NOW)
        html = panel(plan(60))
        assert "上次送达" in html and "下次触发" in html and "每天" in html and "local-receipt-raw" not in html
        rem.pause(*k, 1)
        html = panel(plan(60))
        assert "已暂停" in html and "下次触发" not in html and "上次送达" in html
        rem.resume(*k, 2, NOW)
        rem.delay(*k, 3, NOW+86460)
        assert "稍后提醒" in panel(plan(60))
        rem.cancel(*k, 4)
        html = panel(plan(60))
        assert "已取消" in html and "上次送达" in html and "下次触发" not in html


def renamed_source(tmp):
    from contextlib import closing
    from runnorm.legacy import import_row
    with closing(open_store(tmp / "renamed.db")) as db:
        book = Book(db)
        rem = Reminders(book)
        args = book, rem, "p", "todo:1"
        first = dict(proj="p", text="Old", id="old", grp="manual", q=2)
        new = dict(first, text="New", id="new", full="New")
        import_row(*args, first, {"edits": {"old": "Manual label"}})
        current = import_row(*args, new, {})
        view = draft(book, rem, {"p"}, TODAY, 25, {}, NOW)
        joined, = join_items([new], view, "stamp", [])
        assert joined["id"] == "old" and joined["text"] == "Manual label"
        assert new["id"] == "new" and new["text"] == "New"
        refused(join_items, [first, new], view, "stamp", [])
        refused(join_items, [dict(new, proj="q")], view, "stamp", [])
        book.apply("p", current["id"], "finish", current["rev"], "finish", "owner", 0, NOW, evidence="ok")
        final = draft(book, rem, {"p"}, TODAY, 25, {}, NOW)
        closed, = join_items([new], final, "stamp", [])
        assert closed["fin"] == "已完成"


def exercise(tmp):
    db, book, reminders, facts = sample(tmp)
    projects = {"有序", "协作"}
    before = db.total_changes
    view = draft(book, reminders, projects, TODAY, 120, facts, NOW)
    assert len(view["rows"]) == len({r["id"] for r in view["rows"]}) == 10
    assert all(r["risk"] and r["suggest"] == "2026-01-04" for r in view["rows"])
    row = next(r for r in view["rows"] if r["carry"])
    assert row["deviation"] and row["original_due"] == TODAY and row["reminders"][0]["state"] == "future"
    assert len(draft(book, reminders, {"有序"}, TODAY, 120, facts, NOW)["rows"]) == 5
    missing = draft(book, reminders, projects, TODAY, 120, {}, NOW)
    assert all(r["stale"] and "未知" in r["block"] for r in missing["rows"])
    assert db.total_changes == before
    html = original(view)
    assert "读不到东京 AMD 的推送状态" in html and "合成复核" in html
    assert "<!--A:" not in html and "未发布测试版本" in html
    import re, json
    data = {name:json.loads(re.search('<script id="'+name+'-data" type="application/json">(.*?)</script>', html, re.S)[1])
            for name in ("tasks", "board")}
    for name in data:
        assert {i["id"] for i in data[name]["tasks"]} == {r["legacy"] for r in view["rows"]}
    assert any(s.get("ok") is None for s in data["board"]["schedule"] if s["id"].endswith(".timer"))
    assert "rn-today" not in overlay(html)
    page = overlay(html, today=view)
    assert "实况未知" in page and "原期限" in page and "凭据 104" in page
    refused(overlay, page, today=view)
    refused(overlay, "<html></html>", today=view)
    for bad in ("file:///tmp/x", "javascript:alert(1)", "https://github.com.evil.invalid/x", "https://u@github.com"):
        assert not evidence_link(bad)
    refused(confirm, book, row, "计划人", NOW, row["suggest"], row["rev"], "fail", "")
    saved = confirm(book, row, "计划人", NOW, row["suggest"], row["rev"], "defer", "资源不足")
    assert saved["attrs"]["plan"] == "2026-01-04" and saved["attrs"]["due"] == TODAY
    assert db.execute("SELECT count(*) FROM slots").fetchone()[0] == 0
    assert db.execute("SELECT count(*) FROM tasks").fetchone()[0] == 10
    t = saved["id"]
    book.apply("有序", t, "done", 2, "finish", "计划人", 0, NOW+1)
    after = draft(book, reminders, projects, TODAY, 120, facts, NOW+2)
    finished = next(r for r in after["rows"] if r["id"] == t)
    assert finished["final"] and finished["reminders"][0]["state"] == "stopped"
    assert len(book.rebuild("有序")) == 5
    db.close()
    print("W09: #199 original anchors; 10 timed-case fixtures, carry, manual plan, stale, done, no external writer")


if __name__ == "__main__":
    with TemporaryDirectory() as td:
        exercise(Path(td))
        planning(Path(td))
        renamed_source(Path(td))
        print("W09: confirmed + manual capacity first, adaptive draft, independent next / prior receipts")
