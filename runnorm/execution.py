"""W15: bind execution evidence to a single task attempt, job and owner epoch."""
from dataclasses import asdict, dataclass
from .actions import Action
from .console import text, time_label
from .store import digest, encode, writing
from .today import evidence_link

SCHEMA = """
CREATE TABLE IF NOT EXISTS executions(
 project TEXT, task TEXT, attempt INTEGER, generation INTEGER, owner TEXT, job INTEGER, worker TEXT,
 url TEXT, queued INTEGER, eta INTEGER, state TEXT, observed INTEGER, proof TEXT, released INTEGER,
 PRIMARY KEY(project,task,attempt), UNIQUE(project,job));
"""
TERMINAL = {"success", "failure", "cancelled", "timed_out"}


@dataclass(frozen=True)
class Run:
    project: str
    task: str
    attempt: int
    generation: int
    owner: str
    job: int
    worker: str

    @classmethod
    def from_claim(cls, item, job, worker):
        s = item["state"]
        if s["phase"] != "held" or not worker or type(job) is not int or job <= 0:
            raise ValueError("need a claimed job")
        return cls(item["project"], item["id"], s["attempt"], s["generation"], s["holder"], job, worker)

    def action(self, kind):
        if kind not in ("dispatch", "cancel", "comment"):
            raise ValueError("not an execution effect")
        fields = asdict(self)
        return Action(self.project, kind, str(self.job), digest(fields), encode(fields))


class Runs:
    def __init__(self, book, actions, primary):
        self.book, self.actions, self.primary = book, actions, primary
        self.db = book.db
        if self.db is not actions.db:
            raise ValueError("must share durable state")
        self.db.executescript(SCHEMA)

    def _current(self, run):
        state = self.book.get(run.project, run.task)["state"]
        return (state["phase"] == "held" and state["holder"] == run.owner
                and state["generation"] == run.generation and state["attempt"] == run.attempt
                and self.actions.clock() < state["expires"])

    def record(self, run):
        row = self.db.execute("SELECT * FROM executions WHERE project=? AND task=? AND attempt=?",
                              (run.project, run.task, run.attempt)).fetchone()
        if row and any(row[k] != v for k, v in asdict(run).items()):
            raise ValueError("job or owner changed")
        return dict(row) if row else None

    def register(self, run, url, queued, eta=None):
        if (not evidence_link(url) or not url.endswith(f"/job/{run.job}")
                or type(queued) is not int or queued > self.actions.clock()
                or (eta is not None and (type(eta) is not int or eta < queued))):
            raise ValueError("invalid job reference")
        with writing(self.db):
            if not self._current(run) or self.primary() is not True:
                raise PermissionError("not the current writer")
            old = self.record(run)
            if old:
                if old["url"] != url:
                    raise ValueError("different job link")
                return old
            if self.db.execute("SELECT 1 FROM executions WHERE project=? AND task=? AND released IS NULL",
                               (run.project, run.task)).fetchone():
                raise ValueError("reconcile prior attempt first")
            self.db.execute("""INSERT INTO executions VALUES(?,?,?,?,?,?,?,?,?,?,'queued',NULL,NULL,NULL)""",
                            (*asdict(run).values(), url, queued, eta))
            return self.record(run)

    def observe(self, run, port):
        try:
            result = port.inspect(run)
        except OSError:
            return None
        if (not isinstance(result, dict) or result.get("run") != asdict(run)
                or type(result.get("at")) is not int or not 0 <= self.actions.clock()-result["at"] <= 120
                or not result.get("proof") or result.get("state") not in TERMINAL | {"queued", "running"}):
            return None
        with writing(self.db):
            row = self.record(run)
            if not row or (row["observed"] is not None and row["observed"] > result["at"]):
                return None
            state = result["state"]
            if row["state"] in TERMINAL and row["state"] != state:
                return None
            if row["state"] == "running" and state == "queued":
                return None
            self.db.execute("""UPDATE executions SET state=?,observed=?,proof=?
                WHERE project=? AND job=?""", (state, result["at"], digest(result["proof"]), run.project, run.job))
            return self.record(run)

    def execute(self, run, kind, ticket, port):
        action = run.action(kind)
        if self.primary() is not True or not self.record(run):
            return "denied"

        def eligible():
            latest = self.observe(run, port)
            if not latest or self.primary() is not True or not self._current(run):
                return False
            allowed = {"dispatch": {"queued"}, "cancel": {"queued", "running"}, "comment": TERMINAL}
            return latest["released"] is None and latest["state"] in allowed[kind]

        return self.actions.execute(run.owner, action, ticket, port, current=eligible)

    def release(self, run, port):
        # Reclaim a reservation only. No PID or directory manipulation from a job list.
        if self.primary() is not True:
            return False
        current = self.observe(run, port)
        if not current or current["state"] not in TERMINAL:
            return False
        try:
            stopped = port.stopped(run)
        except OSError:
            return False
        if (not isinstance(stopped, dict) or stopped.get("run") != asdict(run)
                or stopped.get("exited") is not True or not stopped.get("proof")):
            return False
        with writing(self.db):
            if self.primary() is not True or self.record(run)["released"] is not None:
                return False
            self.db.execute("UPDATE executions SET released=? WHERE project=? AND job=?",
                            (self.actions.clock(), run.project, run.job))
            return True

    def view(self, project):
        return [dict(row) for row in self.db.execute("""SELECT * FROM executions
                WHERE project=? ORDER BY queued,attempt""", (project,))]


def panel(rows):
    body = []
    for r in rows:
        label = f'{r["project"]} / {r["job"]} · 尝试 {r["attempt"]} / 代次 {r["generation"]}'
        link = f'<a href="{text(r["url"])}">{text(label)}</a>' if evidence_link(r["url"]) else text(label)
        terminal = r["state"] if r["state"] in TERMINAL else "未核实"
        values = [r["worker"], time_label(r["queued"]), time_label(r["eta"]), r["state"],
                  time_label(r["observed"]), terminal, "已释放" if r["released"] is not None else "保留"]
        body.append(f"<tr><td>{link}</td>" + "".join(f"<td>{text(v)}</td>" for v in values) + "</tr>")
    return ('<article class="rn" id="rn-runs"><h3>执行与回收</h3>'
            '<div class="rn-scroll" role="region" tabindex="0" aria-label="执行回执"><table>'
            '<thead><tr><th>作业</th><th>机器</th><th>排队</th><th>预计结束</th><th>最近状态</th>'
            '<th>证据时间</th><th>终态</th><th>占位</th></tr></thead><tbody>' + "".join(body) + '</tbody></table></div></article>')
