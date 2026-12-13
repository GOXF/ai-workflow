"""W05. Check the assigned subset, not the release number. Never mark a chat as loaded."""
import json
from .engine import decide
from .releases import projection
from .store import writing

SCHEMA = """
CREATE TABLE IF NOT EXISTS work (
 project TEXT, task TEXT, attempt INTEGER, endpoint TEXT, holder TEXT, generation INTEGER,
 started INTEGER, through INTEGER, active INTEGER, channel TEXT, PRIMARY KEY(project,task));
CREATE TABLE IF NOT EXISTS reports (
 project TEXT, task TEXT, attempt INTEGER, due INTEGER, state TEXT,
 PRIMARY KEY(project,task,attempt,due));
CREATE TABLE IF NOT EXISTS gates (
 project TEXT, task TEXT, endpoint TEXT, version TEXT, requested_write INTEGER, reason TEXT, at INTEGER);
"""


class Work:
    def __init__(self, releases):
        self.rules = releases
        self.db = releases.db
        self.db.executescript(SCHEMA)

    def assignment(self, project, task, endpoint):
        row = self.db.execute("SELECT * FROM assignments WHERE project=? AND task=? AND endpoint=?",
                              (project, task, endpoint)).fetchone()
        if not row:
            raise PermissionError("no assignment")
        return row

    def start(self, project, task, endpoint, holder, now, channel=None):
        with writing(self.db):
            self.rules.endpoint(endpoint)
            self.assignment(project, task, endpoint)
            if not holder or type(now) is not int or now < 0:
                raise ValueError("holder and clock required")
            prev = self.db.execute("SELECT * FROM work WHERE project=? AND task=?", (project, task)).fetchone()
            if prev and prev["active"]:
                raise ValueError("active attempt")
            attempt = 1 if not prev else prev["attempt"] + 1
            self.db.execute("INSERT OR REPLACE INTO work VALUES(?,?,?,?,?,?,?,?,1,?)",
                            (project, task, attempt, endpoint, holder, 1, now, now, channel))
            return attempt, 1

    def row(self, project, task):
        row = self.db.execute("SELECT * FROM work WHERE project=? AND task=?", (project, task)).fetchone()
        if not row:
            raise LookupError("unregistered task")
        return row

    def _enabled(self, scope):
        return set(scope).isdisjoint(key for key, in self.db.execute("SELECT name FROM denied"))

    def current(self, project, task):
        r = self.row(project, task)
        return self.assignment(project, task, r["endpoint"])["required"]

    def handoff(self, project, task):
        r = self.row(project, task)
        self.rules.endpoint(r["endpoint"])
        rule = self.assignment(project, task, r["endpoint"])
        if not r["active"] or not self._enabled(json.loads(rule["scope"])):
            raise PermissionError("inactive assignment or withdrawn rule")
        return rule["required"], r["attempt"], r["generation"]

    def _check(self, project, task, holder, token, version, now, write):
        r = self.row(project, task)
        ep = self.db.execute("SELECT * FROM endpoints WHERE name=?", (r["endpoint"],)).fetchone()
        rule = self.assignment(project, task, r["endpoint"])
        scope = json.loads(rule["scope"])
        trusted = ep["verified"]
        verified = (bool(trusted) and not ep["error"] and
                    projection(self.rules.get(trusted), scope) == rule["required"])
        result = decide("gate", required=rule["required"], supplied=version,
                        owner=holder == r["holder"] and token == (r["attempt"], r["generation"]),
                        authorized=bool(ep["allowed"]) and self._enabled(scope),
                        active=bool(r["active"]), verified=verified, closed=ep["mode"] == "chat", write=write)
        self.db.execute("INSERT INTO gates VALUES(?,?,?,?,?,?,?)",
                        (project, task, r["endpoint"], rule["required"], write, result["reason"], now))
        return dict(result, loaded=ep["loaded"], required=rule["required"])

    def check(self, project, task, holder, token, version, now, write=False):
        with writing(self.db):
            return self._check(project, task, holder, token, version, now, write)

    def _owned(self, project, task, holder, token):
        r = self.row(project, task)
        if not r["active"] or r["holder"] != holder or token != (r["attempt"], r["generation"]):
            raise PermissionError("not the current owner")
        return r

    def take(self, project, task, holder, token, successor, endpoint):
        """Authenticated current owner hands over; same attempt keeps its report keys."""
        with writing(self.db):
            r = self._owned(project, task, holder, token)
            if not successor or successor == holder:
                raise ValueError("different holder required")
            self.rules.endpoint(r["endpoint"])
            self.rules.endpoint(endpoint)
            old = self.assignment(project, task, r["endpoint"])
            new = self.assignment(project, task, endpoint)
            if old["scope"] != new["scope"]:
                raise PermissionError("assignment changed")
            self.db.execute("UPDATE work SET holder=?,endpoint=?,generation=generation+1 WHERE project=? AND task=?",
                            (successor, endpoint, project, task))
            return r["attempt"], r["generation"] + 1

    def finish(self, project, task, holder, token):
        with writing(self.db):
            r = self._owned(project, task, holder, token)
            self.db.execute("UPDATE work SET active=0 WHERE project=? AND task=?", (project, task))
            self.db.execute("""UPDATE reports SET state='cancelled'
                               WHERE project=? AND task=? AND attempt=? AND state='queued'""",
                            (project, task, r["attempt"]))

    def tick(self, project, task, holder, token, version, now):
        with writing(self.db):
            r = self.row(project, task)
            if not r["active"]:
                return {"state": "stopped", "due": []}
            gate = self._check(project, task, holder, token, version, now, True)
            if not gate["ok"]:
                return {"state": gate["reason"], "due": []}
            run = decide("progress", started=r["started"], through=r["through"], now=now,
                         active=True, channel=bool(r["channel"]))
            for due in run["due"]:
                self.db.execute("INSERT INTO reports VALUES(?,?,?,?,'queued')",
                                (project, task, r["attempt"], due))
            if run["due"]:
                self.db.execute("UPDATE work SET through=? WHERE project=? AND task=?",
                                (run["due"][-1], project, task))
            return run

    def deliver(self, project, task, holder, token, version, now, due, port):
        """Port is an independently authorized adapter. Commit intent before calling it."""
        key = (project, task, token[0], due)
        receipt = port.lookup(("progress", *key))
        where = " WHERE project=? AND task=? AND attempt=? AND due=?"
        with writing(self.db):
            row = self.db.execute("SELECT state FROM reports"+where, key).fetchone()
            if not row:
                raise LookupError("no such slot")
            if row[0] == "delivered":
                return row[0]
            if receipt == "delivered":
                self.db.execute("UPDATE reports SET state='delivered'"+where, key)
                return "delivered"
            if row[0] != "queued" or receipt != "absent" or now < due:
                return row[0] if receipt == "absent" else "unknown"
            result = self._check(project, task, holder, token, version, now, True)
            if not result["ok"]:
                return result["reason"]
            self.db.execute("UPDATE reports SET state='unknown'"+where, key)
        try:
            answer = port.send(("progress", *key))
        except (OSError, TimeoutError):
            return "unknown"
        if answer == "delivered":
            self.db.execute("UPDATE reports SET state='delivered'"+where, key)
            return "delivered"
        return "unknown"
