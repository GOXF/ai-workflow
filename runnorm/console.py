"""Fragments for #199, never an independent console or a source of authority."""
from datetime import datetime, timezone, timedelta
from html import escape



def text(value):
    return escape(str(value), quote=True)


def time_label(at):
    if at is None:
        return "无回执"
    return datetime.fromtimestamp(at, timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M 北京")


def load_and_verify(rules, name, now, loader):
    """The loader must return the digests it actually read. A refresh is not a load."""
    ep = rules.endpoint(name)
    seq = ep["received"]
    if not seq or ep["mode"] == "chat":
        raise PermissionError("no managed delivery")
    package = rules.get(seq)
    files = {key: rules.read(name, key)["text"] for key in package["entries"]}
    try:
        loaded = loader(files)
    except (OSError, ValueError):
        rules.acknowledge(name, seq, "loaded", now, error=True)
        return False
    if not isinstance(loaded, dict):
        rules.acknowledge(name, seq, "loaded", now, error=True)
        return False
    rules.acknowledge(name, seq, "loaded", now)
    matches = loaded == {key: row["sha256"] for key, row in package["entries"].items()}
    rules.acknowledge(name, seq, "verified", now, error=not matches)
    return matches


def receipts(rules, project, expected):
    db = rules.db
    tip = rules.get()["seq"]
    registered = {r["name"]: r for r in db.execute("SELECT * FROM endpoints WHERE project=?", (project,))}
    rows = []
    for name in sorted(set(expected) | registered.keys()):
        ep = registered.get(name)
        status, action = "未登记", "核对归属后登记"
        tasks = [x[0] for x in db.execute("""SELECT task FROM assignments
                     WHERE project=? AND endpoint=? ORDER BY task""", (project, name))]
        if ep:
            if not ep["allowed"]:
                status, action = "已撤权", "停止派发，核对在途动作"
            elif ep["error"] == "reload failed":
                status, action = "未发布到服务", "修复加载并取回执"
            elif ep["error"]:
                status, action = "验证失败", "核对实际加载摘要"
            elif ep["mode"] == "chat":
                status, action = "封闭端 · 加载未知", "只核验交付"
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='gates'").fetchone():
                    ok = db.execute("""SELECT count(DISTINCT a.task) FROM assignments a JOIN gates g
                        ON a.project=g.project AND a.task=g.task AND a.endpoint=g.endpoint
                        WHERE a.project=? AND a.endpoint=? AND g.requested_write=0
                        AND g.version=a.required AND g.reason='ok'""", (project, name)).fetchone()[0]
                    if ok:
                        action = f"按现行版本复核交付 {ok}/{len(tasks)}，不授写权"
            elif not ep["received"]:
                status, action = "已登记 · 无回执", "检查通道"
            elif ep["received"] != tip:
                status, action = "待补齐", "恢复后补扫"
            elif ep["loaded"] != tip:
                status, action = "已送达 · 加载未知", "等待加载回执"
            elif ep["verified"] != tip:
                status, action = "已加载 · 待验证", "核对摘要"
            else:
                status, action = "验证通过", "无需操作"
        rows.append(dict(project=project, endpoint=name, expected=tip,
                         received=ep["received"] if ep else None,
                         loaded=ep["loaded"] if ep else None,
                         verified=ep["verified"] if ep else None,
                         last_seen=ep["last_seen"] if ep else None,
                         tasks=tasks, reason=status, next=action))
    return rows


STYLE = """<style id="rn-style">
.rn{margin:14px 0 20px;padding:16px 18px;border:1px solid #ccd8d5;border-radius:14px;background:#fff;
color:#1c3230;font-size:14px;line-height:1.55;min-width:0}.rn h3{margin:0 0 4px;font-size:18px;color:#124b40}
.rn p{margin:0 0 10px;color:#536862}.rn .rn-scroll{overflow-x:auto}.rn table{border-collapse:collapse;
width:100%;white-space:nowrap;text-align:left;font-variant-numeric:tabular-nums}
.rn th,.rn td{padding:9px 12px;border-bottom:1px solid #e4ecea;text-align:left;font-size:13px}
.rn th{background:#f2f7f6;color:#395752;font-weight:600}.rn td:first-child{font-weight:600}
.rn .warn{color:#924610}.rn .ok{color:#136252}.rn a{color:#075f76;text-decoration:underline}
.rn button,.rn input,.rn select{font:inherit;min-height:34px;padding:4px 8px;border:1px solid #a4bcb7;
border-radius:6px;background:white;color:#123f38}.rn button{cursor:pointer}.rn button:focus-visible,.rn a:focus-visible{outline:3px solid #087564}
@media(max-width:650px){.rn{padding:12px}.rn th,.rn td{padding:7px}}
</style>"""


def receipt_panel(rows):
    title = "项目 / 执行端", "状态", "期望", "送达", "已加载", "已验证", "任务", "最后回执", "下一步"
    cells = "".join("<th scope='col'>"+h+"</th>" for h in title)
    body = []
    for r in rows:
        versions = [("v"+str(r[k])) if r[k] is not None else "未知"
                    for k in ("expected", "received", "loaded", "verified")]
        tone = "ok" if r["reason"] == "验证通过" else "warn"
        values = [*versions, "、".join(r["tasks"]) or "—", time_label(r["last_seen"]), r["next"]]
        body.append(f'<tr><td>{text(r["project"])} / {text(r["endpoint"])}</td>'
                    f'<td class="{tone}">{text(r["reason"])}</td>'
                    + "".join(f"<td>{text(v)}</td>" for v in values) + "</tr>")
    if not body:
        body.append('<tr><td colspan="9">未接入规则账本 · 实际版本未知</td></tr>')
    return ('<article class="rn" id="rn-sync"><h3>规则同步回执</h3><p>只读 · 页面刷新不代表执行端生效。</p>'
            '<div class="rn-scroll" role="region" aria-label="逐端同步状态" tabindex="0">'
            f'<table><thead><tr>{cells}</tr></thead><tbody>{"".join(body)}</tbody></table></div></article>')


def insert(html, anchor, addition):
    if html.count(anchor) != 1:
        raise ValueError("missing or ambiguous #199 anchor")
    return html.replace(anchor, anchor + addition, 1)


def overlay(html, *, sync=None, today=None, shadow=None, runs=None, health=None, reflection=None):
    if reflection is not None:
        if today is None:
            raise ValueError("project review requires today's authorized tasks")
        from .reflection import panel as review_panel
        html = insert(html, '<div class="ag-p" id="t1">', review_panel(reflection, today))
        html = insert(html, '<div class="ag-p" id="ag-reflect" hidden>',
                      '<p class="meta">个人自问 · 独立保存，不自动进入项目复盘。</p>')
    live = any(value is not None for value in (today, shadow, runs, health))
    if sync is None and not live:
        return html
    if 'id="rn-style"' in html:
        raise ValueError("already enhanced")
    if sync is not None:
        html = insert(html, '<div class="wpane" data-p="rules">', receipt_panel(sync))
    if health is not None:
        from .health import panel as health_panel
        html = insert(html, '<div class="wpane" data-p="live">', health_panel(health))
    if runs is not None:
        from .execution import panel as runs_panel
        html = insert(html, '<div class="wpane" data-p="live">', runs_panel(runs))
    if shadow is not None:
        from .scheduling import panel as schedule_panel
        html = insert(html, '<div class="wpane" data-p="live">', schedule_panel(shadow))
    if live:
        if html.count(LIVE) != 1:
            raise ValueError("missing #199 live renderer")
        html = html.replace(LIVE, LIVE + FRESH, 1)
    if today is not None:
        from .today import panel
        if html.count(PUSH) != 1 or html.count("!s.ok?'没在跑'") != 1:
            raise ValueError("missing #199 schedule status")
        html = html.replace(PUSH, PUSH_STATE, 1).replace("!s.ok?'没在跑'", "s.ok==null?'状态未知':!s.ok?'没在跑'", 1)
        html = insert(html, '<div class="ag-p" id="t1">', panel(today))
        task_api = "return{render:render}})();"
        if html.count(task_api) != 1:
            raise ValueError("missing #199 task detail handler")
        html = html.replace(task_api, """return{render:render,open:function(id){if(byId[id])detail(byId[id])}}})();
document.querySelectorAll('[data-rn-open]').forEach(a=>a.addEventListener('click',function(){
 setTimeout(()=>TG.open(a.dataset.rnOpen),0)}));""", 1)
    return insert(html, '<meta charset="utf-8">', STYLE)


PUSH = """st.className='ag-st'+(P.ok?(P.wx&&ok===bg.length?'':' warn'):' bad');
st.textContent=(P.ok?(P.wx?'推送正常':'微信不通，走 ntfy'):'手机收不到推送')+' · 后台 '+ok+'/'+bg.length+' 在跑';"""
PUSH_STATE = """var unknown=!P||!P.detail||P.detail==='读不到';
st.className='ag-st'+(unknown?' warn':P.ok?(P.wx&&ok===bg.length?'':' warn'):' bad');
st.textContent=(unknown?'推送状态未知':P.ok?(P.wx?'推送正常':'微信不通，走 ntfy'):'手机收不到推送')+
  (!bg.length?' · 后台未接入':bg.some(b=>b.state==='未知')?' · 后台状态不全':' · 后台 '+ok+'/'+bg.length+' 在跑');"""

LIVE = "function render(j){var now=Date.now()/1e3,M={};"
FRESH = """if(!j||j.err||!Number.isFinite(j.at)||j.at>now||now-j.at>300||
 !Array.isArray(j.jobs)||!Array.isArray(j.machines)||!j.machines.length){
 box.textContent="实况未知 · 最近采集："+(j&&Number.isFinite(j.at)&&j.at>0?
 new Date(j.at*1000).toLocaleString("zh-CN",{timeZone:"Asia/Shanghai"})+" 北京":"无回执");
 return;}"""
