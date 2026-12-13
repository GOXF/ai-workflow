"""W07: one logical slot per local schedule revision. No worker is started here."""
from .engine import decide
from .store import writing
from .tasks import present

SCHEMA = """
CREATE TABLE IF NOT EXISTS reminders (
 project TEXT, task TEXT, name TEXT, revision INTEGER, local TEXT, zone TEXT, period TEXT,
 channel TEXT, idx INTEGER, next_at INTEGER, enabled INTEGER, PRIMARY KEY(project,task,name));
CREATE TABLE IF NOT EXISTS slots (
 project TEXT, task TEXT, name TEXT, revision INTEGER, due INTEGER, status TEXT, receipt TEXT,
 PRIMARY KEY(project,task,name,revision,due));
"""
WHERE = " WHERE project=? AND task=? AND name=?"
SLOT = WHERE + " AND revision=? AND due=?"


def occurrence(local, zone, period, index=0):
    return decide("occurrence", local=local, zone=zone, period=period, index=index)["at"]


class Reminders:
    def __init__(self, book):
        self.book, self.db = book, book.db
        self.db.executescript(SCHEMA)

    def get(self, project, task, name):
        row = self.db.execute("SELECT * FROM reminders" + WHERE, (project, task, name)).fetchone()
        if not row:
            raise LookupError("unknown reminder")
        return dict(row)

    def schedule(self, project, task, name, local, zone, period="once", channel=None, *, expected=0):
        if not name or type(expected) is not int:
            raise ValueError("name and revision required")
        due = occurrence(local, zone, period)
        key = project, task, name
        with writing(self.db):
            if not present(self.book.get(project, task)):
                raise ValueError("cannot schedule unknown or finished task")
            old = self.db.execute("SELECT * FROM reminders" + WHERE, key).fetchone()
            if old and old["enabled"] and tuple(old[k] for k in ("local", "zone", "period", "channel")) == (
                    local, zone, period, channel):
                return old["revision"]
            if (old["revision"] if old else 0) != expected:
                raise ValueError("stale reminder")
            if self.db.execute("SELECT 1 FROM slots" + WHERE + " AND status='unknown'", key).fetchone():
                raise ValueError("reconcile pending delivery before rescheduling")
            self.db.execute("UPDATE slots SET status='cancelled'" + WHERE + " AND status='queued'", key)
            self.db.execute("INSERT OR REPLACE INTO reminders VALUES(?,?,?,?,?,?,?,?,0,?,1)",
                            (*key, expected + 1, local, zone, period, channel, due))
        return expected + 1

    def delay(self, project, task, name, expected, to):
        key = project, task, name
        with writing(self.db):
            r = self.get(*key)
            if (r["revision"] != expected or not r["enabled"] or type(to) is not int or to <= r["next_at"]
                    or not present(self.book.get(project, task))):
                raise ValueError("invalid deferral")
            if self.db.execute("SELECT 1 FROM slots" + WHERE + " AND status='unknown'", key).fetchone():
                raise ValueError("reconcile pending delivery")
            self.db.execute("UPDATE slots SET status='cancelled'" + WHERE + " AND status='queued'", key)
            self.db.execute("UPDATE reminders SET next_at=?, revision=revision+1" + WHERE, (to, *key))
            return expected + 1

    def cancel(self, project, task, name, expected):
        key = project, task, name
        with writing(self.db):
            if self.get(*key)["revision"] != expected:
                raise ValueError("stale cancellation")
            self.db.execute("UPDATE reminders SET enabled=0" + WHERE, key)
            self.db.execute("UPDATE slots SET status='cancelled'" + WHERE + " AND status='queued'", key)

    def preview(self, project, task, name, now):
        r = self.get(project, task, name)
        row = self.book.get(project, task)
        key = project, task, name, r["revision"], r["next_at"]
        status = self.db.execute("SELECT status FROM slots" + SLOT, key).fetchone()
        if not r["enabled"] or row["state"]["phase"] in ("done", "cancelled"):
            reason = "stopped"
        elif not row["visible"]:
            reason = "reconcile"
        elif not r["channel"]:
            reason = "unarranged"
        elif status:
            reason = status[0]
        elif now < r["next_at"]:
            reason = "future"
        else:
            reason = "due" if now-r["next_at"] < 48*3600 else "missed"
        return {"state": reason, "slot": key, "channel": r["channel"], "at": r["next_at"]}

    def queue(self, project, task, name, now):
        with writing(self.db):
            result = self.preview(project, task, name, now)
            if result["state"] in ("due", "missed"):
                status = "queued" if result["state"] == "due" else "missed"
                self.db.execute("INSERT INTO slots VALUES(?,?,?,?,?,?,NULL)", (*result["slot"], status))
                result["state"] = status
                if status == "missed":
                    self._advance(result["slot"], now)
            return result

    def _advance(self, key, now):
        r = self.get(*key[:3])
        if (r["revision"], r["next_at"]) != key[3:] or not r["enabled"]:
            return
        if r["period"] == "once":
            self.db.execute("UPDATE reminders SET enabled=0" + WHERE, key[:3])
            return
        # Fast-forward by local occurrences, not fixed UTC seconds through DST.
        step = 86400 * (7 if r["period"] == "weekly" else 1)
        first = occurrence(r["local"], r["zone"], r["period"])
        idx = max(r["idx"] + 1, (now - first)//step - 1)
        while True:
            at = occurrence(r["local"], r["zone"], r["period"], idx)
            if at > now:
                break
            idx += 1
        self.db.execute("UPDATE reminders SET idx=?, next_at=?" + WHERE, (idx, at, *key[:3]))

    def reserve(self, key, now):
        """Commit an intent immediately before an authorized adapter sends; never call twice."""
        with writing(self.db):
            result = self.preview(*key[:3], now)
            if (result["slot"] != key or result["state"] != "queued" or not 0 <= now-key[-1] < 48*3600):
                return False
            self.db.execute("UPDATE slots SET status='unknown'" + SLOT, key)
            return True

    def confirm(self, key, receipt, now):
        with writing(self.db):
            row = self.db.execute("SELECT status,receipt FROM slots" + SLOT, key).fetchone()
            if not row or not receipt or (row[0] == "delivered" and row[1] != receipt):
                raise ValueError("unknown or conflicting receipt")
            if row[0] == "delivered":
                return False
            if row[0] != "unknown" or now < key[-1]:
                raise ValueError("no matching intent")
            self.db.execute("UPDATE slots SET status='delivered',receipt=?" + SLOT, (receipt, *key))
            self._advance(key, now)
            return True
