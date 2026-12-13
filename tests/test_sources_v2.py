"""W10/G03: #199 keyword parser plus explicit project and PR identity; no side effects."""
import runpy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "baseline"), str(ROOT / "tests")]
from inventory import snapshot, CONSOLE
from test_tasks_v2 import refused
from runnorm.sources import Sources, library
from runnorm.tasks import Book
from runnorm.store import open_store
from runnorm.reminders import Reminders


def exercise(tmp):
    public = library()
    assert len(public) >= 28 and all("skipped" in r and "license" in r and "version" in r for r in public.values())
    with snapshot(CONSOLE) as archive:
        archive.extract("console/src/todo_close.py", tmp)
    keywords = runpy.run_path(str(tmp / "console/src/todo_close.py"))["keywords"]
    db = open_store(tmp / "sources.db")
    book = Book(db)
    rem = Reminders(book)
    both = Sources(book, ["north", "south"])
    north = Sources(book, ["north"])
    for p in ("north", "south"):
        both.register(p, "demo/"+p, "v7", "review only", "group overrides")
    ref = sorted(public)[0]
    link = dict(ticket="T-1", pr="P-1", test="case-3")
    for p in ("north", "south"):
        assert both.adopt(p, "1", ref, "adapter", **link)
        assert not both.adopt(p, "1", ref, "adapter", **link)
    both.adopt("north", "2", ref, "writer", ticket="T-1", pr="P-1", test="", omitted="not licensed")
    assert len(both.search(ref=ref)) == 3 and len(north.search(ref=ref)) == 2
    refused(north.search, "south")
    refused(north.adopt, "south", "3", ref, "new", **link)
    before = both.search(project="north")
    both.rebuild("north")
    assert before == both.search(project="north")
    both.refs[ref]["revision"] = "new"
    assert sum(x["review"] for x in both.search(ref=ref)) == 2
    del both.refs[ref]
    assert all(x["state"] == "withdrawn" for x in both.search(ref=ref))
    fields = dict(owner="A", due="2026-01-05", blocked="pending", next="verify")
    task = north.ingest("north", "task1", "todo:1", "修正过期提醒", fields=fields)["id"]
    for i, source in enumerate(("issue:1", "promise:1", "audit:1", "pr:demo/north#8")):
        north.ingest("north", f"related:{i}", source, "同一承诺", link=task)
    refused(north.ingest, "north", "wrong", "pr:demo/south#8", "other", link=task)
    assert len(book.all("north")) == 1
    rem.schedule("north", task, "a", "2026-01-01T09:30", "Asia/Shanghai", channel="test")
    repo = {"full_name": "demo/north"}
    pr = dict(number=8, merged=True, base=dict(repo=repo), merge_commit_sha="a"*40,
              body="关闭待办：修正过期提醒")
    def settle(verified=True, **changes):
        return north.settle("north", dict(repository=repo, action="closed", pull_request=dict(pr, **changes)),
                            verified, keywords, 100)
    assert settle(False) == settle(merged=False) == settle(merge_commit_sha=None) == "read-only"
    assert settle(body="可能已完成") == settle(body="关闭待办：无匹配") == settle(number=88) == "review"
    child = north.split("north", task, "child", "a", "修正另一项")
    assert settle(body="关闭待办：修正") == "review"
    assert settle() == "settled" and settle() == "already-settled"
    assert not rem.get("north", task, "a")["enabled"]
    row = book.get("north", task)
    book.apply("north", task, "reopen", row["rev"], "reopen", "reviewer", row["state"]["generation"], 200, confirm=True)
    assert settle() == "already-settled" and book.get("north", task)["state"]["phase"] == "open"
    assert child["attrs"]["commitment"] == task
    for status in ("failed", "unknown", "confirmed", "failed"):
        north.record_external("north", "todo:1", status, "proof" if status == "confirmed" else "")
    assert db.execute("SELECT status FROM source_checks").fetchone()[0] == "confirmed"
    assert len(book.rebuild("north")) == 2
    db.close()
    print("W10/G03:", len(public), "historical references, impact isolation; 5 sources → 1 task; unique merge only")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        exercise(Path(tmp))
