"""W22: validate a private, independently observed handback. No server or browser input."""
from dataclasses import asdict
import re

from .actions import Action
from .store import digest, encode
from .trial import grade

# Reproduced by baseline/units.py from the pinned #199 templates, not the rendered examples.
TEMPLATES = "1b9e92bdf828672b80a1483c83678665c15604b5d9f9e609cdc4b2d9b035ff8e"
PERIODS = {"ci-state": 120, "task-remind": 300, "infra-page-gen": 3600,
           "expiry-remind": 86400, "expiry-whois": 86400, "reflect-push": 50400}
DAEMONS = {"infra-page-refresh", "infra-tunnel", "task-watch"}
CHECKS = {"windows-x64", "linux-x86_64", "linux-arm64", "chat", "file", "browser", "http", "cli", "mcp",
          "legacy", "authorization", "compatibility", "performance", "rollback", "generation_lock", "joint"}


def _hash(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)


def _units(units, at):
    expected = {base+".service" for base in DAEMONS | PERIODS.keys()} | {base+".timer" for base in PERIODS}
    if set(units) != expected or digest({k: u["source"] for k, u in units.items()}) != TEMPLATES:
        raise ValueError("unverified #199 template set")
    for name, unit in units.items():
        # All three digests refer to the same normalized effective definition, including overrides.
        if (not _hash(unit["rendered"]) or unit["rendered"] != unit["loaded"]
                or unit["loaded"] != unit["running"] or not _hash(unit["proof"])):
            raise ValueError("unit render, load or execution mismatch")
        base, suffix = name.rsplit(".", 1)
        if suffix == "timer" or base in DAEMONS:
            if unit["active"] is not True:
                raise ValueError("inactive timer or daemon")
        if suffix == "timer":
            trigger = unit["last_trigger"]
            service = units[base + ".service"]
            # Oneshots normally exit: require a successful run for the latest timer activation.
            if (type(trigger) is not int or not 0 <= at-trigger <= PERIODS[base]
                    or type(service["last_success"]) is not int or not trigger <= service["last_success"] <= at
                    or service["activation"] != unit["activation"] or not _hash(unit["activation"])):
                raise ValueError("missing or stale timer execution")


def _private(report):
    for group in ("extensions", "downstream", "backups"):
        expected, results = report["inventory"][group], report["results"][group]
        if (not isinstance(expected, list) or len(set(expected)) != len(expected)
                or not all(_hash(key) for key in expected) or set(expected) != set(results)
                or (not expected and group != "extensions")):
            raise ValueError("incomplete private inventory")
        for result in results.values():
            if result["verified"] is not True or not _hash(result["proof"]):
                raise ValueError("unverified private item")
            if group == "backups" and (not _hash(result["backup"]) or result["restored"] != result["backup"]):
                raise ValueError("unverified restore")


def request(plan, revision, report, now):
    """Issue only a request. Its digest binds the reviewer, plan, version and every item of evidence."""
    try:
        scope = digest(asdict(plan))
        at = report["at"]
        reviewer = report["reviewer"]
        if (report["mode"] != "observed" or report["scope"] != scope or report["revision"] != revision
                or type(at) is not int or not 0 < at <= now or report["complete"] is not True
                or not isinstance(reviewer, str) or not reviewer or reviewer != reviewer.strip()
                or reviewer in (plan.owner, plan.original, plan.replacement)):
            raise ValueError("wrong scope, version or reviewer")
        checks = report["checks"]
        if set(checks) != CHECKS or any(c["passed"] is not True or not _hash(c["proof"]) for c in checks.values()):
            raise ValueError("missing platform, adapter or joint verification")
        trial = report["trial"]
        if trial["independent"] is not True or not grade(trial["result"], trial["page"])["threshold"]:
            raise ValueError("independent W09 result missing")
        _units(report["units"], at)
        _private(report)
        return Action(plan.project, "acceptance", plan.kind, digest(report),
                      encode(dict(scope=scope, revision=revision, reviewer=reviewer)))
    except (LookupError, TypeError, AttributeError):
        raise ValueError("incomplete W22 evidence") from None
