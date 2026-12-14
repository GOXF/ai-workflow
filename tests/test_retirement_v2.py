"""W24: synthetic boundaries only. No event is posted and no compatibility route is removed."""
from collections import Counter
from contextlib import closing
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "baseline")]
from compat import PUBLIC, inventory, packages, packed
from restore import members, restore, sha
from runnorm.acceptance import request as acceptance_request
from runnorm.cutover import DAY
from runnorm.retirement import Review, coverage, register_clients
from test_acceptance_v2 import Fixture, fixture, observe_week
from test_handoff_v2 import exercise as handoff
from test_tasks_v2 import refused

AT = 1800000000
TARGET = "page:#tasks"


def exercise(tmp):
    public = inventory()
    assert Counter(r["channel"] for r in public.values()) == dict(
        page=26, browser=13, command=5, callback=5, timer=6, service=9, downstream=1, dormant=1)
    assert all(e["recommendation"] == "keep" and e["observation"] is e["owner"] is None for e in public.values())
    assert {"page:#reflect", "page:#workflow [live]", "browser:POST /__tasks/state",
            "callback:POST /__gh/hook pull_request", "timer:task-remind.timer"} <= public.keys()
    refused(register_clients, public, {})
    client = dict(owner="maintainer", restore="private stable alias", period=DAY)
    roster = dict(downstream={"repo": client}, dormant={"one": client, "two": dict(client, period=45*DAY)})
    entries = register_clients(public, roster)
    for name in ("timer:task-remind.timer", "callback:POST /__gh/hook push", TARGET):
        partial = public.copy()
        del partial[name]
        refused(register_clients, partial, roster)
    for change in (dict(group="other"), dict(minimum=1), dict(restore="unchecked")):
        drift = deepcopy(public)
        drift["timer:task-remind.timer"].update(change)
        refused(register_clients, drift, roster)

    def history(days):
        return {k: dict(owner="maintainer", recovery_proof="checked", restore=e["restore"], complete=True,
                        period=max(e["minimum"] or 0, DAY),
                        intervals=[dict(start=AT-days*DAY, stop=AT, calls=0, proof=k, complete=True)])
                for k, e in entries.items()}

    data = history(45)
    assert coverage(entries, AT, data) == 45*DAY
    refused(coverage, entries, AT, history(44))
    short = register_clients(public, dict(downstream={"repo": client}, dormant={"one": client}))
    records = history(30)
    del records["dormant:two"]
    assert coverage(short, AT, records) == 30*DAY
    records[TARGET]["intervals"][0]["start"] += 1
    refused(coverage, short, AT, records)
    for name in ("timer:task-remind.timer", "callback:POST /__gh/hook pull_request", "dormant:one",
                 "downstream:repo", "browser:GET /__ci/state", "command:gen.py --force"):
        touched = deepcopy(data)
        touched[name]["intervals"][0]["calls"] = 1
        refused(coverage, entries, AT, touched)
    for patch in (dict(period=None), dict(owner=""), dict(complete=False), dict(recovery_proof=""), dict(restore="old")):
        invalid = deepcopy(data)
        invalid[TARGET].update(patch)
        refused(coverage, entries, AT, invalid)
    head = data[TARGET]["intervals"][0]
    span = [dict(head, stop=AT-DAY), dict(head, start=AT-DAY, proof="last")]
    data[TARGET]["intervals"] = span
    assert coverage(entries, AT, data) == 45*DAY
    for patch in (dict(start=AT-DAY+1), dict(start=AT-DAY-1), dict(stop=AT-1), dict(calls=False),
                  dict(calls=-1), dict(complete=False), dict(proof=head["proof"])):
        wrong = deepcopy(data)
        wrong[TARGET]["intervals"][1].update(patch)
        refused(coverage, entries, AT, wrong)

    # Exercise W22 → W23 → W24 together. All observations and approvals are synthetic.
    lab = Fixture(tmp / "isolated.db", "notify")
    with closing(lab.db) as db:
        lab.now = AT - 7*DAY
        gate, tickets = lab.pilot, lab.tickets
        assert Review(gate, entries, lambda *_: None).decide(TARGET)["recommendation"] == "keep"
        lab.drain_old()
        report = fixture(lab)
        audit = acceptance_request(lab.plan, "rev", report, lab.now)
        tickets["audit"] = dict(audit.expected("reviewer"), expires=4102444800)
        lab.overrides.update(acceptance=report, review_ticket="audit")
        lab.flip("new")
        observe_week(lab)
        week = gate.signoff()
        assert lab.now == AT and week.object == "week:notify"
        observe = lambda scope: dict(scope=scope, mode="observed", complete=True, at=AT, history=data)
        review = Review(gate, entries, observe)
        assert review.decide(TARGET)["recommendation"] == "keep"
        tickets["week"] = dict(week.expected("owner"), expires=4102444800)
        trimmed = deepcopy(entries)
        del trimmed["timer:task-remind.timer"]

        def incomplete(scope):
            sample = deepcopy(observe(scope))
            del sample["history"]["timer:task-remind.timer"]
            return sample

        refused(Review(gate, trimmed, incomplete).request, TARGET, "week")
        trimmed = deepcopy(entries)
        trimmed["dormant:two"]["group"] = "other"
        refused(Review(gate, trimmed, observe).request, TARGET, "week")
        assert review.decide(TARGET, "week")["recommendation"] == "keep"
        approval = review.request(TARGET, "week")
        tickets["retire"] = dict(approval.expected("maintainer"), expires=4102444800)
        decision = lambda: review.decide(TARGET, "week", "retire")["recommendation"]
        assert decision().startswith("eligible")
        assert review.decide("page:#home", "week", "retire")["recommendation"] == "keep"
        for change in (dict(complete=False), dict(at=AT-120), dict(mode="synthetic"), dict(scope="other")):
            review.observe = lambda scope: dict(observe(scope), **change)
            assert decision() == "keep"
        review.observe = observe
        tickets["retire"]["revoked"] = True
        assert decision() == "keep"
        tickets["retire"]["revoked"] = False
        timer = data["timer:task-remind.timer"]["intervals"][0]
        timer["calls"] = 1
        assert decision() == "keep"
        timer["calls"] = 0

        def during_approval(change):
            def reader(token):
                if token == "retire":
                    change()
                return tickets.get(token)

            gate.ops.reader = reader
            assert decision() == "keep"
            gate.ops.reader = tickets.get

        during_approval(lambda: timer.update(calls=1))
        timer["calls"] = 0
        during_approval(lambda: timer.update(proof="different"))
        timer["proof"] = "timer:task-remind.timer"
        for token in ("week", "audit"):
            during_approval(lambda: tickets[token].update(revoked=True))
            tickets[token].pop("revoked")
        assert decision().startswith("eligible")
        during_approval(lambda: gate.freeze("owner", 3))
        assert gate.state()["phase"] == "frozen" and not lab.calls
        assert not db.execute("SELECT 1 FROM effects").fetchone()
        print("W22→W24: registered inventory, independent week, recheck calls / evidence / revocations / freeze")


def recover(tmp):
    from runnorm.sources import Sources, library
    from runnorm.store import open_store
    from runnorm.tasks import Book

    approved = {p: (ROOT / p).read_bytes() for p in PUBLIC}
    refused(packages, dict(approved, **{"auth.json": b"not for export"}), "0"*40)
    output = packages(approved, "0"*40)
    for key in ("compatibility.zip", "recovery.zip"):
        blob = output[key]
        path, target = tmp / key, tmp / key[:-4]
        path.write_bytes(blob+b"changed")
        refused(restore, path, sha(blob), target)
        assert not target.exists()
        path.write_bytes(blob)
        receipt = restore(path, sha(blob), target)
        assert not receipt["started"] and receipt["verified"] == len(PUBLIC)+2
        assert {p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()} == set(PUBLIC) | {
            "baseline/preview.zip", "ENTRIES.json"}
        assert all((target / p).read_bytes() == data for p, data in approved.items())
        # Keep the synthetic ledger outside the restored source. Both CLI invocations use the unpacked copy.
        with TemporaryDirectory(dir=tmp) as ledger:
            handoff(Path(ledger), cli_root=target)
        # A source-only recovery package is not evidence that every previously used reference was withdrawn.
        catalog_db = tmp / (key+".db")
        with closing(open_store(catalog_db)) as db:
            src = Sources(Book(db), ["p"])
            src.register("p", "demo/test", "v1", "read", "")
            src.adopt("p", "1", sorted(library())[0], "view", ticket="T", pr="P", test="preview")
        probe = """import sys
from pathlib import Path
from runnorm import sources
assert Path(sources.__file__).resolve() == Path.cwd() / "runnorm/sources.py"
from runnorm.sources import Sources
from runnorm.store import open_store
from runnorm.tasks import Book
db = open_store(sys.argv[1])
row, = Sources(Book(db), ["p"]).search()
assert row["state"] == "unknown" and row["review"] and row["test"] == "preview"
db.close()"""
        subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", probe, str(catalog_db)],
                       check=True, cwd=target, timeout=60)
        preview = tmp / (key+".html")
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", "-m", "runnorm", "preview", str(preview)],
                                cwd=target, capture_output=True, timeout=100)
        assert result.returncode == 0, result.stderr
        html = preview.read_text(encoding="utf8")
        assert "未接入规则账本 · 实际版本未知" in html and "已采纳 · 查看待办" in html
        assert 'id="rn-today"' in html and "connect-src 'none'" in html and "fetch(" not in html
        trial = tmp / (key+".trial.html")
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", "-m", "runnorm", "trial", str(trial)],
                                cwd=target, capture_output=True, timeout=100)
        assert result.returncode == 0 and trial.read_text(encoding="utf8").count("data-task=") == 10
        try:
            restore(path, sha(blob), target)
        except FileExistsError:
            pass
        else:
            raise AssertionError("overwrote an existing directory")
    broken = members(output["compatibility.zip"])
    broken["bin/ci/guardstate.py"] += b"changed"
    bad = tmp / "changed.zip"
    bad.write_bytes(packed(broken))
    refused(restore, bad, sha(bad.read_bytes()), tmp / "changed")
    refused(members, packed({"../outside": b"no"}))
    assert not (tmp / "changed").exists()
    code = """from runnorm.preview import original
from runnorm.console import overlay
from runnorm.actions import Action, Actions
from runnorm.store import open_store
from pathlib import Path
import sys
assert 'id="tasks-data"' in original() and 'id="rn-style"' not in overlay(original())
db = open_store(Path(sys.argv[1]))
ops = Actions(db, lambda _: None, lambda *_: False, lambda: 42)
assert ops.execute("actor", Action("p","notify","one","v1","test"), "missing", None) == "denied"
db.close()
"""
    subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", code, str(tmp / "local.db")], check=True,
                   timeout=100, cwd=target)
    assert not (target / ".git").exists()


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        exercise(Path(folder))
        recover(Path(folder))
    print("W24: 66 public paths/groups retained; 30/45 days, gaps, calls, ownership, independent approval; "
          "two offline packages restored; no service or retirement")
