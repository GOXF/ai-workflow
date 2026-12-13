"""W09: limit to the caller's authorized projects. Never persist a generated plan."""
from datetime import date, timedelta
from urllib.parse import urlsplit
import re

from .console import text, time_label
from .legacy import legacy_row
from .tasks import FINAL

STATES = {"future": "已安排", "due": "待入队", "unarranged": "未安排", "queued": "已排队",
          "delivered": "已送达", "unknown": "结果未知", "reconcile": "待对账", "stopped": "已停止",
          "missed": "已错过", "cancelled": "已取消"}


def evidence_link(url):
    try:
        s = urlsplit(url)
        return bool(s.scheme == "https" and s.hostname == "github.com" and not s.username and
                    not s.password and not s.query and not s.fragment and s.port is None and
                    not any(c.isspace() or c == "\\" for c in url))
    except (TypeError, ValueError):
        return False


def draft(book, reminders, projects, day, capacity, facts, now):
    when = date.fromisoformat(day)
    if type(capacity) is not int or capacity < 0:
        raise ValueError("capacity in minutes required")
    items = [x for project in set(projects) for x in book.all(project)]
    states = {(x["project"], x["id"]): x["state"]["phase"] for x in items}
    rows = []
    for item in items:
        a = item["attrs"]
        p, tid = item["project"], item["id"]
        fact = facts.get((p, tid), {})
        at = fact.get("at")
        stale = (type(at) is not int or at <= 0 or not 0 <= now-at <= 300 or fact.get("error")
                 or not item["visible"])
        block = str(a.get("blocked") or fact.get("waiting") or "")
        if any(states.get((p, dep)) != "done" for dep in a.get("depends", [])):
            block = "依赖未完成"
        final = item["state"]["phase"] in FINAL
        due = a.get("due", "")
        original = a.get("plan") or day
        carry = original < day and not final
        urgent = bool(due and due <= day) or bool(a.get("commitment"))
        if stale and not final:
            block = "数据未知 · 先核对来源"
        confirm = a.get("confirmed", False)
        manual = confirm or bool(a.get("deferral"))
        date_choice = original if final or original >= day else day
        risk = (not final and bool(stale or block or fact.get("needs_me") or (due and due < day)))
        view = legacy_row(item)
        upcoming = []
        for name, in book.db.execute("SELECT name FROM reminders WHERE project=? AND task=? ORDER BY next_at", (p, tid)):
            reminder = reminders.get(p, tid, name)
            current = reminders.preview(p, tid, name, now)
            latest = book.db.execute("""SELECT status FROM slots WHERE project=? AND task=? AND name=?
                                      ORDER BY revision DESC, due DESC LIMIT 1""", (p, tid, name)).fetchone()
            state = current["state"]
            if latest and latest[0] == "delivered" and not reminder["enabled"]:
                state = "delivered"
            upcoming.append(dict(name=name, state=state, at=current["at"], zone=reminder["zone"],
                                 period=reminder["period"], channel=reminder["channel"] or "无通道"))
        rows.append(dict(id=tid, legacy=view["id"], project=p, title=view["text"], rev=item["rev"],
                         owner=a.get("owner") or item["state"]["holder"] or "待认领",
                         order=a.get("order", 0), group=view["grp"], q=view["q"], due=due,
                         original_due=item["original_due"], plan=date_choice, prior=original, carry=carry,
                         commitment=a.get("commitment", ""), confirmed=confirm, manual=manual,
                         minutes=a.get("minutes", 0), priority=a.get("priority", 4), urgent=urgent,
                         block=block, risk=risk, final=final, phase=item["state"]["phase"],
                         at=at if type(at) is int else None, stale=bool(stale), evidence=a.get("evidence", ""),
                         reason=a.get("deferral", ""), next=a.get("next") or fact.get("next", "核对任务"),
                         progress=fact.get("progress", "未知"), link=fact.get("link", ""),
                         resource=fact.get("resource", "未知"), check=fact.get("check", "未知"),
                         pr=fact.get("pr", "未关联"), receipt=fact.get("receipt", "未知"), reminders=upcoming))
    rows.sort(key=lambda r: (r["final"], not r["risk"], not r["urgent"], r["priority"], r["order"],
                             r["due"] or "9999", r["project"], r["id"]))
    left = capacity
    for r in rows:
        r["suggest"] = r["plan"]
        if not r["final"] and r["plan"] == day:
            if r["block"] or r["minutes"] > left:
                r["suggest"] = (when + timedelta(days=1)).isoformat()
                r["reason"] = r["reason"] or r["block"] or "容量不足"
            else:
                left -= r["minutes"]
        r["deviation"] = (r["confirmed"] and not r["final"] and r["prior"] < day)
    return dict(day=day, capacity=capacity, left=left, rows=rows)


def confirm(book, row, actor, now, date_value, revision, event, reason):
    """Only the host's internal task adapter can apply an explicit confirmation."""
    item = book.get(row["project"], row["id"])
    if revision != row["rev"] or (date_value != row["prior"] and not reason.strip()):
        raise ValueError("confirm the displayed revision and explain a new date")
    return book.apply(row["project"], row["id"], event, revision, "edit", actor, item["state"]["generation"],
                      now, changes={"plan": date_value, "confirmed": True, "deferral": reason})


def detail(r):
    url = r["link"]
    link = f'<a href="{text(url)}" target="_blank" rel="noreferrer">查看作业</a>' if evidence_link(url) else ""
    facts = [("责任人", r["owner"]), ("等待", r["block"] or "无"), ("最近进展", r["progress"]),
             ("采集", time_label(r["at"])), ("检查", "未知" if r["stale"] else r["check"]),
             ("资源", "未知" if r["stale"] else r["resource"]), ("PR", r["pr"]),
             ("执行回执", r["receipt"]), ("凭证", r["evidence"] or "暂无"),
             ("承诺", r["commitment"] or "无"), ("原期限", r["original_due"] or "未设"),
             ("延期原因", r["reason"] or "无"), ("下一步", r["next"])]
    desc = "".join(f"<div><dt>{k}</dt><dd>{text(v)}</dd></div>" for k, v in facts)
    return (f'<details><summary>查看证据</summary><dl>{desc}</dl>'
            f'<a href="#tasks" data-rn-open="{text(r["legacy"])}">任务明细</a> · <a href="#workflow">工作流</a> {link}</details>')


def panel(view):
    rows = view["rows"]
    def options(key):
        return "".join(f'<option>{text(v)}</option>' for v in sorted({r[key] for r in rows}))
    cards = []
    for r in rows:
        label = ({"done": "已完成", "cancelled": "已取消"}.get(r["phase"]) or r["block"]
                 or ("确认计划未完成" if r["deviation"] else "已确认" if r["confirmed"] else "建议"))
        reminders = " · ".join(f'{STATES[x["state"]]} {time_label(x["at"])} / {text(x["zone"])} / '
                               f'{text(x["period"])} / {text(x["channel"])}' for x in r["reminders"])
        status = "已确认" if r["confirmed"] and r["prior"] == r["plan"] else "草稿"
        adjustment = "" if r["final"] else (
            f'<label>计划日期 <input type="date" value="{text(r["suggest"])}"></label>'
            f'<button type="button" data-adjust>调整草稿</button><output>{status}</output>')
        cards.append(f'''<li data-project="{text(r["project"])}" data-owner="{text(r["owner"])}"
             data-date="{text(r["plan"])}" data-task="{text(r["id"])}" class="{"flag" if r["risk"] else ""}">
            <div class="rn-key">{text(r["project"])} · {text(r["owner"])} · P{r["priority"]} · {r["minutes"]} 分钟</div>
            <strong>{text(r["title"])}</strong> <b class="{"warn" if r["risk"] else "ok"}">{text(label)}</b>
            <div>原期限 {text(r["original_due"] or "未设")} · {"昨日未完 · " if r["carry"] else ""}提醒：{reminders or "未启用"}</div>
            {adjustment}{detail(r)}</li>''')
    return f'''<article class="rn" id="rn-today"><h3>今日计划</h3>
      <p>可用 {view["capacity"]} 分钟 · 草稿余量 {view["left"]} 分钟 · 只调整本页草稿，不派工、不改原期限。</p>
      <div class="rn-filter"><label>日期 <input data-filter="date" type="date" value="{text(view["day"])}"></label>
      <label>项目 <select data-filter="project"><option value="">全部</option>{options("project")}</select></label>
      <label>负责人 <select data-filter="owner"><option value="">全部</option>{options("owner")}</select></label>
      <output aria-live="polite"></output></div>
      <ul>{"".join(cards)}</ul><p class="rn-empty" hidden>没有匹配的任务；未连接的来源不计入完成数。</p></article>
      <style>#rn-today ul{{list-style:none;padding:0;margin:0}}#rn-today li{{border-top:1px solid #dbe4e2;
      padding:14px 12px;line-height:1.8;overflow-wrap:anywhere}}#rn-today li.flag{{border-left:3px solid #bd692c}}
      #rn-today strong{{font-size:17px;margin-right:8px}}#rn-today summary{{cursor:pointer;color:#075f76}}
      #rn-today .rn-key,#rn-today dt{{color:#536862;font-size:13px}}#rn-today dl{{display:grid;gap:10px;
      grid-template-columns:repeat(auto-fit,minmax(150px,1fr))}}#rn-today dd{{margin:0}}
      #rn-today .rn-filter{{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-bottom:14px}}
      #rn-today button{{margin:5px 8px}}#rn-today [hidden]{{display:none!important}}</style>
      <script>(()=>{{const el=document.getElementById("rn-today"), filters=[...el.querySelectorAll("[data-filter]")];
      function refresh(){{let n=0;for(const card of el.querySelectorAll("li[data-task]")){{
      card.hidden=!filters.every(f=>!f.value||card.dataset[f.dataset.filter]===f.value);if(!card.hidden)n++}}
      el.querySelector(".rn-filter output").textContent=n+" 项";el.querySelector(".rn-empty").hidden=n!==0}}
      for(const f of filters)f.onchange=refresh;refresh();
      for(const b of el.querySelectorAll("[data-adjust]"))b.onclick=()=>{{let li=b.closest("li"),v=li.querySelector("input").value;
      if(v)li.querySelector("output").textContent="草稿 "+v+" · 待确认"}}}})()</script>'''


def adapt_generator(code):
    """Insert only after #199 has assigned original IDs and before history is generated."""
    anchor = "    cur={i['id'] for i in items}"
    if code.count(anchor) != 1 or "runnorm_items(" in code:
        raise ValueError("unrecognized or already extended task generator")
    return code.replace(anchor, "    items=runnorm_items(items,stamp)\n" + anchor)


def join_items(items, view, stamp, groups):
    # Do not use the title as a join key. A collision needs an operator, not a guess.
    result = {item["id"]: item.copy() for item in items}
    if len(result) != len(items):
        raise ValueError("ambiguous original id")
    ids = set()
    for row in view["rows"]:
        key = row["legacy"]
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", key) or key in ids:
            raise ValueError("ambiguous task id")
        ids.add(key)
        target = result.get(key)
        if target:
            if target["proj"] != row["project"]:
                raise ValueError("project mismatch")
            continue
        group = row["group"]
        if group != "other" and group not in {g[0] for g in groups}:
            groups.append((group, group, r"(?!)"))
        target = dict(id=key, text=row["title"], full=row["title"], proj=row["project"], date="",
                      q=row["q"], grp=group, due=row["due"], you=False, added=stamp)
        if row["final"]:
            target["fin"] = "已完成" if row["phase"] == "done" else "已取消"
        result[key] = target
    return list(result.values())
