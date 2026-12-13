"""Read #199 task/board formats. The caller supplies reviewed source IDs, never title matching."""
from .store import digest
from .tasks import Review


def import_row(book, reminders, project, source, row, manual, zone="Asia/Shanghai", channel=None):
    legacy = row.get("id")
    if not isinstance(legacy, str) or not legacy:
        raise Review("missing legacy ID")
    group = manual.get("assign", {}).get(legacy, row.get("grp", "other"))
    order = manual.get("order", {}).get(group, [])
    fields = dict(q=manual.get("qset", {}).get(legacy, row.get("q", 4)),
                  group=group, order=order.index(legacy) if legacy in order else len(order),
                  edit=manual.get("edits", {}).get(legacy, ""),
                  due=manual.get("due", {}).get(legacy, row.get("due", "")))
    done = legacy in manual.get("done", {}) or row.get("fin") in ("正本已勾", "页面标完成")
    missing = bool(row.get("fin")) and not done
    key = digest([source, row, fields, done])
    result = book.ingest(project, "import:" + key, source, row["text"], legacy=legacy, fields=fields)
    task = result["id"]
    if result["state"]["phase"] in ("done", "cancelled"):
        return result
    if missing and not result["visible"]:
        return result
    if done or missing:
        return book.apply(project, task, "status:" + key, result["rev"], "finish" if done else "missing",
                          "import", result["state"]["generation"], 0, evidence="legacy:" + legacy)
    for i, value in enumerate(manual.get("remind", {}).get(legacy, [])):
        name = "manual:" + str(i)
        try:
            reminders.get(project, task, name)
        except LookupError:
            reminders.schedule(project, task, name, value, zone, channel=channel)
    return book.get(project, task)


def legacy_row(item):
    attrs = item["attrs"]
    # #199 truncates task keys at 20 in groups-state. Keep the full ID in the book.
    return dict(id=item["legacy"] or item["id"][:20], stable_id=item["id"], text=attrs.get("edit") or item["title"],
                proj=item["project"], q=attrs.get("q", 4), grp=attrs.get("group", "other"),
                due=attrs.get("due", ""), fin={"done": "已完成", "cancelled": "已取消"}.get(item["state"]["phase"], ""),
                sources=item["sources"], order=attrs.get("order", 0), plan=attrs.get("plan", ""),
                status=item["state"]["phase"] if item["visible"] else "需对账")
