"""W24. Evaluate evidence only: this module has no deletion, deployment or traffic switch."""
from dataclasses import asdict
import json

from .actions import Action
from .cutover import DAY
from .store import digest, encode

CLIENTS = {"downstream", "dormant"}
CHANNELS = CLIENTS | {"page", "browser", "callback", "command", "timer", "service"}

# Pinned #199 public routes from baseline.compat.inventory(), excluding private rosters and display copy.
PUBLIC_ROUTES = "eefe27cad7d3f1e9ad2a6c0b9ce63d0df8aa429eca26843ca0faeb0c45b531e8"


def _public(entries):
    routes = {k: row for k, row in entries.items() if row["channel"] not in CLIENTS}
    fields = ("channel", "group", "minimum", "restore", "source")
    if digest({k: [r.get(field) for field in fields] for k, r in routes.items()}) != PUBLIC_ROUTES:
        raise ValueError("incomplete or changed #199 public routes")
    return routes


def register_clients(entries, clients):
    """Replace the two public unknowns by the complete private roster, never a group average."""
    scoped = _public(entries)
    if set(clients) != CLIENTS or not all(clients.values()):
        raise ValueError("unknown roster")
    for channel in ("downstream", "dormant"):
        for key, info in clients[channel].items():
            if (type(key) is not str or not key.strip() or type(info.get("period")) is not int or info["period"] <= 0
                    or not all(type(info.get(k)) is str and info[k].strip() for k in ("owner", "restore"))):
                raise ValueError("unverified client")
            scoped[channel+":"+key] = dict(channel=channel, group="all", minimum=info["period"],
                                            owner=info["owner"], restore=info["restore"])
    return scoped


def coverage(entries, at, history):
    """All times are UTC seconds, intervals are [start, stop). No extrapolation over unobserved time."""
    if (type(at) is not int or {row["channel"] for row in entries.values()} != CHANNELS
            or set(history) != set(entries)):
        raise ValueError("incomplete inventory")
    longest = 30*DAY
    for name, entry in entries.items():
        h = history[name]
        period = h.get("period")
        if (entry.get("unregistered") or type(period) is not int or period <= 0 or period < (entry["minimum"] or 0)
                or (entry.get("owner") and entry["owner"] != h.get("owner"))
                or not all(type(h.get(k)) is str and h[k].strip() for k in ("owner", "recovery_proof"))
                or h.get("restore") != entry["restore"] or h.get("complete") is not True):
            raise ValueError("unknown period, owner, coverage or recovery: "+name)
        longest = max(longest, period)

    for name, h in history.items():
        cursor, seen = at, set()
        for segment in reversed(h["intervals"]):
            if cursor <= at-longest:
                if type(segment.get("stop")) is not int or segment["stop"] > cursor:
                    raise ValueError("overlapping evidence: "+name)
                continue
            if (not all(type(segment.get(k)) is int for k in ("start", "stop", "calls"))
                    or segment["stop"] != cursor or not 0 <= segment["start"] < cursor
                    or type(segment.get("proof")) is not str or not segment["proof"].strip()
                    or segment["proof"] in seen or segment.get("complete") is not True):
                raise ValueError("gap or invalid evidence: "+name)
            if segment["calls"] != 0:
                raise ValueError("legacy use or unknown count: "+name)
            seen.add(segment["proof"])
            cursor = segment["start"]
        if cursor > at-longest:
            raise ValueError("observation too short: "+name)
    return longest


class Review:
    """The host supplies a verified private inventory and independent measurement reader."""
    def __init__(self, pilot, entries, observe):
        self.pilot, self.entries, self.observe = pilot, entries, observe

    def request(self, name, week_ticket):
        plan = self.pilot.state()["plan"]
        ops = self.pilot.ops
        _public(self.entries)
        if any(r["group"] != "all" for r in self.entries.values() if r["channel"] in CLIENTS):
            raise ValueError("private clients must cover every group")
        entry = self.entries[name]
        week = self.pilot.signoff()
        if not ops.permitted(plan.owner, week, week_ticket):
            raise PermissionError("pilot owner sign-off missing")
        scope = digest([asdict(plan), self.entries])
        sample = self.observe(scope)
        if (not isinstance(sample, dict) or sample.get("mode") != "observed" or sample.get("scope") != scope
                or sample.get("complete") is not True or type(sample.get("at")) is not int
                or not 0 <= ops.clock()-sample["at"] <= 60):
            raise ValueError("not a fresh, complete observation")
        history = sample["history"]
        if set(history) != set(self.entries):
            raise ValueError("unknown or unobserved caller")
        # Shared rendering, callback, timer and client paths remain blockers even for a quiet page.
        group = entry["group"]
        related = {k: v for k, v in self.entries.items()
                   if group == "all" or v["group"] in ("all", group)}
        longest = coverage(related, sample["at"], {k: history[k] for k in related})
        detail = dict(scope=scope, evidence=digest(sample), owner=history[name]["owner"],
                      recover=entry["restore"], period=longest, week=digest(week.detail))
        return Action(plan.project, "retire", name, digest(detail), encode(detail))

    def decide(self, name, week_ticket=None, approval=None):
        keep = dict(entry=name, recommendation="keep")
        try:
            action = self.request(name, week_ticket)
            owner = json.loads(action.detail)["owner"]
            if not approval or approval == week_ticket or not self.pilot.ops.permitted(owner, action, approval):
                return dict(keep, reason="separate retirement approval missing")
            # An approval lookup may outlive a freeze, revocation or a new legacy call.
            if self.request(name, week_ticket) != action:
                return dict(keep, reason="retirement evidence changed")
        except (TypeError, ValueError, OSError, LookupError, AttributeError) as exc:
            return dict(keep, reason=type(exc).__name__+": incomplete or unapproved evidence")
        return dict(entry=name, recommendation="eligible for controlled retirement", proof=action.version)
