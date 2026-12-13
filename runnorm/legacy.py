"""Read #199 task/board formats. The caller supplies reviewed source IDs, never title matching."""
import re

from .store import digest, writing
from .tasks import FINAL, Review


def import_row(book, reminders, project, source, row, manual, zone="Asia/Shanghai", channel=None, *, sent=None):
    legacy = row.get("id")
    if (not isinstance(legacy, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,20}", legacy)
            or row.get("proj", project) != project or reminders.db is not book.db):
        raise Review("missing legacy ID, wrong project or different ledger")
    if sent is not None and not isinstance(sent, dict):
        raise Review("invalid legacy delivery ledger")
    overrides = {field: manual[k][legacy] for k, field in (
        ("assign", "group"), ("qset", "q"), ("edits", "edit"), ("due", "due")) if legacy in manual.get(k, {})}
    group = overrides.get("group", row.get("grp", row.get("auto", "other")))
    order = manual.get("order", {}).get(group, [])
    if legacy in order:
        overrides["order"] = order.index(legacy)
    fields = dict(group=group, order=len(order), edit="", q=row.get("q", 4), due=row.get("due", ""))
    fields.update({k: v for k, v in overrides.items() if k != "due"})
    done = bool(manual.get("done", {}).get(legacy)) or row.get("fin") in ("正本已勾", "页面标完成")
    missing = bool(row.get("fin")) and not done
    times = manual.get("remind", {}).get(legacy)
    if isinstance(times, str):
        times = [times]
    if times is not None and (not isinstance(times, list) or len(times) > 20 or
                              not all(isinstance(t, str) and t for t in times)):
        raise Review("invalid reminder list")
    key = digest([source, legacy, row["text"], fields, overrides, done, missing, times, manual.get("saved")])
    with writing(book.db):
        old = book.db.execute("SELECT task FROM task_events WHERE project=? AND event=?",
                              (project, "import:"+key)).fetchone()
        if old:
            result = book.get(project, old[0])
        else:
            result = book.ingest(project, "import:"+key, source, row["text"], legacy=legacy, fields=fields)
        task = result["id"]
        if result["state"]["phase"] in FINAL:
            return result
        if not old:
            previous = book.db.execute("SELECT saved,checksum FROM legacy_reads WHERE project=? AND task=?",
                                       (project, task)).fetchone()
            stamp = manual.get("saved")
            if stamp is not None:
                if not isinstance(stamp, str) or not re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", stamp):
                    raise Review("invalid #199 save time")
                checksum = digest(manual)
                if previous and (stamp < previous[0] or (stamp == previous[0] and checksum != previous[1])):
                    raise Review("stale or ambiguous #199 snapshot")
                book.db.execute("INSERT OR REPLACE INTO legacy_reads VALUES(?,?,?,?)",
                                (project, task, stamp, checksum))
                if times is None and "remind" in manual:
                    # A full #199 save omits keys whose last time was removed.
                    times = manual["remind"].get(result["legacy"], [])
            elif previous and (overrides or times is not None or legacy in manual.get("done", {})):
                raise Review("unversioned manual changes after a dated snapshot")
            changes = {k: v for k, v in overrides.items() if result["attrs"].get(k) != v}
            if changes:
                result = book.apply(project, task, "manual:"+key, result["rev"], "edit", "import",
                                    result["state"]["generation"], 0, changes=changes)
            if done or missing:
                return book.apply(project, task, "status:"+key, result["rev"], "finish" if done else "missing",
                                  "import", result["state"]["generation"], 0, evidence="legacy:"+legacy)
        if result["visible"]:
            _times(reminders, result, None if old else times, zone, channel, sent or {})
        return result


def _times(reminders, item, times, zone, channel, sent):
    key = item["project"], item["id"]
    current = list(reminders.db.execute("""SELECT name,local,revision,enabled FROM reminders
                                         WHERE project=? AND task=? AND name LIKE 'manual:%'""", key))
    aliases = [s[7:] for s in item["sources"] if s.startswith("legacy:")]
    ids = {r["local"]: r["name"] for r in current}
    if len(ids) != len(current):
        raise Review("duplicate historical reminder times")
    if times is not None:
        # The array index changes on reorder. Reuse each original time's slot instead.
        index = 0
        names = set(ids.values())
        for value in dict.fromkeys(times):
            if value not in ids:
                while f"manual:{index}" in names:
                    index += 1
                name = f"manual:{index}"
                reminders.schedule(*key, name, value, zone, channel=channel)
                ids[value] = name
                names.add(name)
        for r in current:
            if r["local"] not in times and (r["enabled"] or reminders.get(*key, r["name"])["change"] == "paused"):
                reminders.cancel(*key, r["name"], r["revision"])
    for value, name in ids.items():
        if any(legacy+"|"+value in sent for legacy in aliases):
            reminders.legacy_sent(*key, name)


def legacy_row(item):
    attrs = item["attrs"]
    # #199 truncates task keys at 20 in groups-state. Keep the full ID in the book.
    return dict(id=item["legacy"] or item["id"][:20], stable_id=item["id"], text=attrs.get("edit") or item["title"],
                proj=item["project"], q=attrs.get("q", 4), grp=attrs.get("group", "other"),
                due=attrs.get("due", ""), fin={"done": "已完成", "cancelled": "已取消"}.get(item["state"]["phase"], ""),
                sources=item["sources"], order=attrs.get("order", 0), plan=attrs.get("plan", ""),
                status=item["state"]["phase"] if item["visible"] else "需对账")
