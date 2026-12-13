"""Synthetic positive and negative contracts only, NOT a real W22 or W23 sign-off."""
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/"baseline")]
from units import audit
from runnorm.acceptance import CHECKS, PERIODS, request
from runnorm.actions import Action, Actions
from runnorm.cutover import DAY, Pilot
from runnorm.store import digest
from test_cutover_v2 import Lab
from test_tasks_v2 import refused


class Fixture(Lab):
    def controller(self, db):
        def allowed(actor, project, kind):
            return project == "p" and ((actor == "owner" and kind in self.grants)
                                       or (actor, kind) in {("reviewer", "acceptance"), ("maintainer", "retire")})
        return Pilot(Actions(db, self.tickets.get, allowed, lambda: self.now), self.observe, synthetic=False)

    def observe(self, plan, epoch):
        return {"mode": "observed", **super().observe(plan, epoch)}

    def drain_old(self):
        self.pilot.register("owner", self.plan)
        self.pilot.freeze("owner", 0)
        self.writers = []
        assert not self.pilot.drain("owner")


def fixture(lab):
    attested = {}
    for row in audit()["units"]:
        name = row["name"]
        base, suffix = name.rsplit(".", 1)
        unit = dict(row, loaded=row["rendered"], running=row["rendered"], proof=digest(name),
                    active=base not in PERIODS or suffix == "timer", activation=digest(base))
        if suffix == "timer":
            unit["last_trigger"] = lab.now-30
        elif base in PERIODS:
            unit["last_success"] = lab.now-20
        attested[name] = unit
    checks = {key: dict(passed=True, proof=digest(key)) for key in CHECKS}
    inventory = {key: [digest(key)] for key in ("downstream", "extensions", "backups")}
    results = {key: {item: dict(verified=True, proof=digest(item)) for item in ids} for key, ids in inventory.items()}
    results["backups"][digest("backups")].update(backup=digest("before"), restored=digest("before"))
    answers = [[i, 6000, 1, i, i] for i in range(10)]
    trial = dict(independent=True, page=digest("exercise"), result=dict(page=digest("exercise"), answers=answers))
    return dict(mode="observed", at=lab.now, scope=digest(asdict(lab.plan)), revision="rev", reviewer="reviewer",
                checks=checks, trial=trial, inventory=inventory, results=results, units=attested, complete=True)


def boundaries(lab, report):
    def validate(value):
        return request(lab.plan, "rev", value, lab.now)

    for patch in (dict(mode="synthetic"), dict(reviewer="owner"), dict(reviewer="new"), dict(complete=1),
                  dict(at=lab.now+1), dict(scope="other"), dict(revision="unloaded"), dict(units={}),
                  dict(inventory={}), dict(results={}), dict(checks={}), dict(trial=None)):
        refused(validate, dict(report, **patch))
    for key in CHECKS:
        item = deepcopy(report)
        item["checks"][key]["passed"] = False
        refused(validate, item)
    for key in report["inventory"]:
        item = deepcopy(report)
        item["results"][key].clear()
        refused(validate, item)
    item = deepcopy(report)
    item["results"]["backups"][digest("backups")]["restored"] = digest("stale")
    refused(validate, item)
    for name, patch in (("infra-page-refresh.service", dict(active=False)),
                        ("task-watch.service", dict(loaded=None)), ("infra-tunnel.service", dict(source="drift")),
                        ("ci-state.timer", dict(active=None)), ("ci-state.timer", dict(last_trigger=lab.now-121)),
                        ("task-remind.service", dict(last_success=lab.now-31)),
                        ("task-remind.service", dict(activation=digest("previous"))),
                        ("task-remind.service", dict(running=digest("previous")))):
        item = deepcopy(report)
        item["units"][name].update(patch)
        refused(validate, item)
    item = deepcopy(report)
    item["trial"]["independent"] = False
    refused(validate, item)
    item["trial"]["independent"] = True
    item["trial"]["result"]["answers"][1][1] = 10001
    validate(item)
    item["trial"]["result"]["answers"][2][2] = 3
    refused(validate, item)
    return validate(report)


def observe_week(lab):
    pilot = lab.pilot
    for day in range(7):
        lab.now += DAY
        lab.overrides["interval"] = dict(start=lab.now-DAY, stop=lab.now, proof=digest(day), executions=1,
                                         receipts=1, single=True, authorized=True)
        pilot.observe_day()
        pilot.observe_day()
        assert pilot.week()["days"] == day+1 and pilot.week()["executions"] == day+1
        if day < 6:
            refused(pilot.signoff)
    assert pilot.signoff().object == "week:" + lab.plan.kind


def exercise(tmp):
    lab = Fixture(tmp / "test.db", "create")
    pilot = lab.pilot
    lab.overrides = dict(mode="synthetic")
    refused(pilot.register, "owner", lab.plan)
    lab.overrides = {}
    lab.drain_old()
    refused(pilot.request, "new")
    report = fixture(lab)
    review = boundaries(lab, report)
    lab.overrides.update(acceptance=report, review_ticket="independent")
    refused(pilot.request, "new")
    lab.tickets["independent"] = dict(review.expected("reviewer"), expires=4102444800)
    assert lab.ops.execute("reviewer", review, "independent", lab) == "denied"
    assert not lab.ops.record(review)
    move = pilot.request("new")
    refused(pilot.transfer, "owner", "new", "independent")
    ticket = lab.approve(move)
    report["checks"]["http"]["proof"] = digest("new result")
    refused(pilot.transfer, "owner", "new", ticket)
    report["checks"]["http"]["proof"] = digest("http")

    def drift(key):
        if key == ticket:
            lab.overrides["writers"] = ["other"]
        return lab.tickets.get(key)

    lab.ops.reader = drift
    refused(pilot.transfer, "owner", "new", ticket)
    lab.ops.reader = lab.tickets.get
    del lab.overrides["writers"]
    assert pilot.state()["phase"] == "drained"
    lab.flip("new")
    lab.db.close()
    lab.connect()
    pilot = lab.pilot
    assert pilot.state()["epoch"] == 3
    observe_week(lab)
    lab.overrides["inflight"] = 1
    refused(pilot.signoff)
    del lab.overrides["inflight"]
    lab.tickets["independent"]["revoked"] = True
    writer = pilot.writer("new", 3)
    create = Action("p", "create", "followup", "v2", "fixture only")
    assert writer.execute("owner", create, lab.approve(create), lab) == "denied"
    assert not lab.calls and pilot.state()["phase"] == "frozen"
    assert not lab.db.execute("SELECT 1 FROM effects").fetchone()
    lab.writers = []
    assert pilot.drain("owner") == []
    refused(pilot.request, "new")
    lab.flip("old")
    assert pilot.state()["writer"] == "old"
    lab.db.close()
    print("W22→23 synthetic contract: 15 units, 16 checks, private inventory, independent handback; "
          "incomplete/changed/revoked denied, rollback preserved, no real sign-off or writes")


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        exercise(Path(folder))
