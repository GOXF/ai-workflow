"""W11: separate permits per effect. No built-in network transport or implicit fallback."""
from dataclasses import asdict, dataclass
from pathlib import Path
import sys

from .store import digest, writing

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin/ci"))
import guardstate

SCHEMA = """
CREATE TABLE IF NOT EXISTS effects (
 id TEXT PRIMARY KEY, project TEXT, kind TEXT, object TEXT, content TEXT,
 status TEXT, receipt TEXT, tries INTEGER, touched INTEGER, reason TEXT);
"""
KINDS = {"notify", "writeback", "deploy", "dispatch", "cancel", "comment", "repair", "cutover", "retire"}


@dataclass(frozen=True)
class Action:
    project: str
    kind: str
    object: str
    version: str
    detail: str

    def __post_init__(self):
        if self.kind not in KINDS or not all(type(v) is str and v.strip() for v in asdict(self).values()):
            raise ValueError("incomplete action")

    @property
    def key(self):
        # The business key is independent of account, restart and approval renewal.
        return digest([self.project, self.kind, self.object, self.version])

    def expected(self, principal):
        return dict(action=self.kind, project=self.project, object=self.object,
                    version=self.version, content=digest(self.detail), principal=principal)


class Actions:
    def __init__(self, db, reader, allowed, clock):
        self.db, self.reader, self.allowed, self.clock = db, reader, allowed, clock
        self.db.executescript(SCHEMA)

    def preview(self, actor, action):
        if self.allowed(actor, action.project, "read") is not True:
            raise PermissionError("no preview authority")
        return {"id": action.key, "kind": action.kind, "object": action.object, "status": "preview"}

    def permitted(self, actor, action, ticket):
        return (bool(actor and ticket) and self.allowed(actor, action.project, action.kind) is True
                and guardstate.permits(ticket, action.expected(actor), self.reader))

    def record(self, action):
        row = self.db.execute("SELECT * FROM effects WHERE id=?", (action.key,)).fetchone()
        if row and row["content"] != digest(action.detail):
            raise ValueError("idempotency key reused for different content")
        return dict(row) if row else None

    def _save(self, action, status, reason, receipt=None):
        with writing(self.db):
            old = self.record(action)
            if not old:
                raise ValueError("no intent")
            if old["status"] == "confirmed":
                if receipt and old["receipt"] != receipt:
                    raise ValueError("conflicting proof")
                return "confirmed"
            if status == "confirmed" and (not isinstance(receipt, str) or not receipt.strip()):
                raise ValueError("missing proof")
            self.db.execute("UPDATE effects SET status=?,receipt=?,touched=?,reason=? WHERE id=?",
                            (status, receipt, self.clock(), reason, action.key))
            return status

    def reconcile(self, action, port):
        old = self.record(action)
        if not old:
            raise LookupError("intent missing")
        if old["status"] == "confirmed":
            return "confirmed"
        try:
            result = port.lookup(action.key)
        except (OSError, TimeoutError):
            return "unknown"
        if not isinstance(result, dict) or result.get("key") != action.key:
            return "unknown"
        if result.get("state") == "confirmed" and result.get("proof"):
            return self._save(action, "confirmed", "readback", result["proof"])
        return old["status"]

    def execute(self, actor, action, ticket, port, prepare=None):
        if not self.permitted(actor, action, ticket):
            return "denied"
        with writing(self.db):
            old = self.record(action)
            if not old:
                self.db.execute("INSERT INTO effects VALUES(?,?,?,?,?,'unknown',NULL,1,?,'intent')",
                                (action.key, action.project, action.kind, action.object, digest(action.detail), self.clock()))
        if old:
            return self.reconcile(action, port)
        if prepare and prepare() is not True:
            return self._save(action, "blocked", "object changed")
        return self._submit(actor, action, ticket, port)

    def _submit(self, actor, action, ticket, port):
        if not self.permitted(actor, action, ticket):
            return self._save(action, "blocked", "authorization changed")
        try:
            result = port.apply(action.key, action)
        except (OSError, TimeoutError):
            return self.reconcile(action, port)
        if not isinstance(result, dict) or result.get("key") != action.key:
            return "unknown"
        state = result.get("state")
        if state == "confirmed" and result.get("proof"):
            return self._save(action, "confirmed", "acknowledged", result["proof"])
        if state in ("queued", "failed"):
            return self._save(action, state, "awaiting reconciliation")
        return "unknown"

    def send(self, actor, action, ticket, port, reminders, slot):
        if (action.kind != "notify" or action.project != slot[0] or action.object != slot[1]
                or action.version != digest(slot)):
            return "denied"
        status = self.execute(actor, action, ticket, port, lambda: reminders.reserve(slot, self.clock()))
        if status == "confirmed":
            reminders.confirm(slot, self.record(action)["receipt"], self.clock())
        return status
