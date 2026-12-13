"""W10: project-scoped reference adoption and conservative local settlement of #199 tasks."""
import json
from pathlib import Path
import re
import sys

from .store import digest, encode, writing
from .tasks import Review, present

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bin"))
import reflib

SCHEMA = """
CREATE TABLE IF NOT EXISTS consumers (
 project TEXT PRIMARY KEY, repo TEXT UNIQUE, version TEXT, scope TEXT, customization TEXT);
CREATE TABLE IF NOT EXISTS adoption_events (
 project TEXT, ref TEXT, event TEXT, record TEXT, PRIMARY KEY(project,event));
CREATE TABLE IF NOT EXISTS adoption (
 project TEXT, ref TEXT, point TEXT, record TEXT, PRIMARY KEY(project,ref,point));
CREATE TABLE IF NOT EXISTS source_checks (
 project TEXT, source TEXT, status TEXT, proof TEXT, PRIMARY KEY(project,source));
"""


def library():
    rows = reflib.load(str(ROOT / "references/items"))
    return {x["slug"]: dict(title=x["title"], url=x["url"], license=x["license"], version=x["snapshot"],
            status=x["status"], used=x["sections"]["借鉴了"], skipped=x["sections"]["没借鉴"],
            type=x["type"], revision=digest(x)) for x in rows}


class Sources:
    def __init__(self, book, projects):
        self.book, self.db = book, book.db
        self.projects = frozenset(projects)
        self.refs = library()
        self.db.executescript(SCHEMA)

    def require(self, project):
        if project not in self.projects:
            raise PermissionError("project not authorized")

    def register(self, project, repo, version, scope, customization):
        self.require(project)
        if not all((version, scope)) or not re.fullmatch(r"[\w-]+/[\w.-]+", repo):
            raise ValueError("repository and use scope required")
        self.db.execute("INSERT INTO consumers VALUES(?,?,?,?,?)",
                        (project, repo, version, scope, customization))

    def adopt(self, project, event, ref, point, *, ticket, pr, test, omitted=""):
        self.require(project)
        info = self.refs[ref]
        if (not event or not ticket or not pr or not point or not (test or omitted)
                or not self.db.execute("SELECT 1 FROM consumers WHERE project=?", (project,)).fetchone()):
            raise ValueError("missing consumer, evidence or non-adoption reason")
        record = encode(dict(ref=ref, point=point, ticket=ticket, pr=pr, test=test, omitted=omitted,
                             license=info["license"], version=info["version"], revision=info["revision"]))
        with writing(self.db):
            old = self.db.execute("SELECT record FROM adoption_events WHERE project=? AND event=?",
                                  (project, event)).fetchone()
            if old and old[0] != record:
                raise Review("conflicting handback")
            if old:
                return False
            self.db.execute("INSERT INTO adoption_events VALUES(?,?,?,?)", (project, ref, event, record))
            self.db.execute("INSERT OR REPLACE INTO adoption VALUES(?,?,?,?)", (project, ref, point, record))
            return True

    def rebuild(self, project):
        self.require(project)
        with writing(self.db):
            self.db.execute("DELETE FROM adoption WHERE project=?", (project,))
            for ref, record in self.db.execute("SELECT ref,record FROM adoption_events WHERE project=? ORDER BY rowid",
                                               (project,)):
                self.db.execute("INSERT OR REPLACE INTO adoption VALUES(?,?,?,?)",
                                (project, ref, json.loads(record)["point"], record))

    def search(self, project=None, ref=None):
        if project is not None:
            self.require(project)
        found = []
        for p in sorted(self.projects if project is None else (project,)):
            for slug, body in self.db.execute("SELECT ref,record FROM adoption WHERE project=? ORDER BY ref,point", (p,)):
                if ref is not None and ref != slug:
                    continue
                row = json.loads(body)
                state = ("withdrawn" if slug not in self.refs else
                         "changed" if row["revision"] != self.refs[slug]["revision"] else "current")
                found.append(dict(row, project=p, state=state, review=not row["omitted"] and state != "current"))
        return found

    def ingest(self, project, event, source, title, *, link=None, fields=None):
        self.require(project)
        if not re.fullmatch(r"(todo|issue|pr|audit|promise|split):\S+", source):
            raise Review("unknown source kind")
        if source.startswith("pr:"):
            row = self.db.execute("SELECT repo FROM consumers WHERE project=?", (project,)).fetchone()
            if not row or not source.startswith("pr:" + row[0] + "#"):
                raise Review("wrong repository")
        return self.book.ingest(project, event, source, title, link=link, fields=fields)

    def split(self, project, task, event, part, title):
        self.require(project)
        parent = self.book.get(project, task)
        if not present(parent) or not part:
            raise Review("no active parent")
        return self.ingest(project, event, "split:" + task + ":" + part, title,
                           fields={"commitment": task, "owner": parent["attrs"].get("owner", "")})

    def settle(self, project, payload, verified, keywords, now):
        """Called *after* webhook verification and merge readback. Never writes markdown or sends."""
        self.require(project)
        pr = payload.get("pull_request") or {}
        repo = payload.get("repository", {}).get("full_name")
        number, sha = pr.get("number"), pr.get("merge_commit_sha")
        target = self.db.execute("SELECT repo FROM consumers WHERE project=?", (project,)).fetchone()
        if (verified is not True or not target or repo != target[0] or payload.get("action") != "closed"
                or pr.get("merged") is not True or type(number) is not int or number <= 0
                or not isinstance(sha, str) or not re.fullmatch("[a-f0-9]{40}", sha)
                or pr.get("base", {}).get("repo", {}).get("full_name") != repo):
            return "read-only"
        source = f"pr:{repo}#{number}"
        event = "settle:" + source + ":" + sha
        if self.db.execute("SELECT 1 FROM task_events WHERE project=? AND event=?", (project, event)).fetchone():
            return "already-settled"
        task = self.book.resolve(project, source)
        names = keywords(pr.get("body", ""))
        if not task or len(names) != 1:
            return "review"
        items = [x for x in self.book.all(project) if present(x)
                 and names[0] in x["title"]]
        if len(items) != 1 or items[0]["id"] != task or items[0]["state"]["phase"] != "open":
            return "review"
        row = items[0]
        self.book.apply(project, task, event, row["rev"], "finish", "verified-merge", row["state"]["generation"],
                        now, evidence=source + "@" + sha)
        return "settled"

    def recover_external(self, effects, actor, action, ticket, port, current):
        self.require(action.project)
        if action.kind != "writeback" or effects.db is not self.db:
            raise ValueError("not a matching writeback")
        return effects.recover(actor, action, ticket, port, current,
                               lambda proof: self.record_external(action.project, action.key, "confirmed", proof))

    def record_external(self, project, source, status, proof):
        self.require(project)
        if status not in ("unknown", "failed", "confirmed") or (status == "confirmed" and not proof):
            raise ValueError("unverified result")
        self.db.execute("""INSERT INTO source_checks VALUES(?,?,?,?) ON CONFLICT(project,source)
                         DO UPDATE SET status=excluded.status,proof=excluded.proof
                         WHERE source_checks.status!='confirmed'""", (project, source, status, proof))
