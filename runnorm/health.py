"""W16: run independently from the scheduler; read facts, never kill or transfer a job."""
import json
from pathlib import Path
import sys
import time

from .console import text, time_label
from .engine import decide
from .store import digest, encode, open_store, writing

SCHEMA = """
CREATE TABLE IF NOT EXISTS checks(
 subject TEXT PRIMARY KEY, checked INTEGER, snapshot TEXT, signal TEXT);
CREATE TABLE IF NOT EXISTS alarms(
 subject TEXT, opened INTEGER, reason TEXT, cleared INTEGER, PRIMARY KEY(subject,opened));
"""
LABELS = {
    "loop": ("调度主循环停摆", "停派，独立巡检恢复记录"),
    "lost": ("执行端失联", "隔离，撤销旧写权并核对在途结果"),
    "quarantine": ("等待隔离对账", "确认旧写权已撤销、旧实例已对账"),
    "stale": ("采集已过期", "先恢复采集，不推断空闲"),
    "unknown": ("证据不足", "核实独立信号"),
    "pressure": ("磁盘拥塞", "限制新增重任务，恢复后逐级放量"),
    "approval": ("等待审批", "到时提醒审批人"),
    "dependency": ("等待依赖", "复核依赖和持有人"),
    "heartbeat": ("心跳中断", "独立核实服务存活"),
    "computing": ("静默计算", "继续观察资源与进度"),
    "stalled": ("疑似停滞", "核实持有人、依赖与进展，不自动终止"),
    "running": ("正常", "继续观察"),
}


class Monitor:
    def __init__(self, db):
        self.db = db
        db.executescript(SCHEMA)

    def check(self, project, worker, ci, signals, now, maximum=1):
        if not project or not worker or type(now) is not int or now < 0 or type(maximum) is not int or maximum < 1:
            raise ValueError("invalid observation")
        key = digest([project, worker])
        with writing(self.db):
            row = self.db.execute("SELECT * FROM checks WHERE subject=?", (key,)).fetchone()
            previous = json.loads(row["snapshot"]) if row else {}
            fingerprint = digest([ci, signals, maximum])
            if row and now <= row["checked"]:
                if row["checked"] == now and row["signal"] == fingerprint:
                    return previous
                raise ValueError("observation time did not advance")
            # sched.at is written by dispatch.write_status after its loop, not by cistat or watch.
            approval = signals.get("approval")
            waiting = bool(approval and type(signals.get("remind")) is int)
            facts = dict(now=now, collected=ci.get("at"), error=bool(ci.get("err")),
                         loop_step=(ci.get("sched") or {}).get("at"), heartbeat=signals.get("heartbeat"),
                         executor=signals.get("executor"), progress=signals.get("progress"),
                         pressure=signals.get("pressure"), computing=signals.get("computing"),
                         approval=waiting, dependency=bool(signals.get("dependency")),
                         previous_limit=previous.get("limit", 0), max_heavy=maximum)
            report = decide("health", facts=facts)
            if previous.get("isolated") and not (signals.get("fenced") is True and signals.get("reconciled") is True):
                report.update(isolated=True, alert=True, limit=0)
                if report["reason"] not in ("lost", "loop"):
                    report.update(reason="quarantine")
            if report["limit"] > previous.get("limit", 0) and previous:
                if now < previous["next"] or facts["loop_step"] <= (previous["loop_step"] or 0):
                    report.update(limit=previous["limit"], next=max(previous["next"], now))
            if report["reason"] == "approval":
                report.update(next=max(now, signals["remind"]), approval=approval)
            report.update(project=project, worker=worker, checked=now, collected=facts["collected"],
                          loop_step=facts["loop_step"], progress=facts["progress"], heartbeat=facts["heartbeat"],
                          executor=facts["executor"], changed=bool(signals.get("changed")))
            if previous.get("alert") and previous["reason"] != report["reason"]:
                self.db.execute("UPDATE alarms SET cleared=? WHERE subject=? AND cleared IS NULL", (now, key))
            if report["alert"] and previous.get("reason") != report["reason"]:
                self.db.execute("INSERT INTO alarms VALUES(?,?,?,NULL)", (key, now, report["reason"]))
            self.db.execute("INSERT OR REPLACE INTO checks VALUES(?,?,?,?)", (key, now, encode(report), fingerprint))
            return report


def panel(health):
    rows = []
    for item in health:
        label, advice = LABELS[item["reason"]]
        cells = [item["worker"], label, time_label(item["collected"]), time_label(item["loop_step"]),
                 time_label(item["executor"]), time_label(item["progress"]), "告警" if item["alert"] else "观察",
                 time_label(item["next"]), advice + (" · " + item["approval"] if item.get("approval") else "")]
        rows.append("<tr>" + "".join(f"<td>{text(v)}</td>" for v in cells) + "</tr>")
    return ('<article class="rn" id="rn-health"><h3>独立巡检</h3><p>页面变化不代表任务进展。只读，不自动终止。</p>'
            '<div class="rn-scroll" role="region" tabindex="0" aria-label="独立巡检"><table>'
            '<thead><tr><th>机器</th><th>判断</th><th>采集</th><th>主循环</th><th>执行端</th><th>进展</th>'
            '<th>告警</th><th>下次检查</th><th>建议</th></tr></thead><tbody>' + "".join(rows) + '</tbody></table></div></article>')


def main(argv):
    if len(argv) != 1 or not Path(argv[0]).is_absolute():
        raise SystemExit("usage: python -m runnorm.health ABSOLUTE_PRIVATE_DB < observation.json")
    payload = json.load(sys.stdin)
    db = open_store(argv[0])
    try:
        report = Monitor(db).check(payload["project"], payload["worker"], payload["ci"], payload["signals"],
                                   int(time.time()))
        print(encode(report))
        return 1 if report["alert"] else 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
