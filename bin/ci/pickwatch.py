"""调度用的「原定机器空不空」（docs/plans/dispatch-pick.md，用户 2026-12-10 18:24 北京批）。
机器清单 /root/ops/machines.json（AIW_MACHINES 可改）里给机器写 "labels": ["<编译机标签>", ...]，
调度就能按标签查到原定机器；探测与比法同 bin/pick.py。每台机器探测结果缓存 TTL 秒（防 SSH 防爆破误封）。
busy(标签)：True = 忙或连不上（可接走），False = 空闲（不接），None = 清单里没有这台、说不准（退回旧的离线判断）。"""
import json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import pick

TTL = 60
DEFAULT = os.environ.get("AIW_MACHINES", os.path.join(os.environ.get("AIW_OPS", "/root/ops"), "machines.json"))


class PickWatch:
    def __init__(self, path=DEFAULT, probe=pick.probe, now=time.time, enabled=True):
        self.path, self.probe, self.now, self.cache, self.enabled = path, probe, now, {}, enabled
        self._machines, self._loaded = [], -1e9

    def machines(self):
        if self.now() - self._loaded > 300:   # 清单 5 分钟重读一次，录入新机器不用重启调度
            try:
                with open(self.path) as f: self._machines = json.load(f)
            except (OSError, ValueError): self._machines = []
            self._loaded = self.now()
        return self._machines or []

    def machine(self, label):
        for m in self.machines():
            if label in (m.get("labels") or []): return m
        return None

    def busy(self, label):
        m = self.machine(label) if (self.enabled and label) else None
        if not m or m.get("can_run", True) is not True or m.get("disabled", False) is not False or m.get("enabled", True) is not True:
            return None   # 清单没有、或规则禁止连（没放开的甲骨文机器）：说不准
        name, t = m.get("name", label), self.now()
        hit = self.cache.get(name)
        if not hit or t - hit[0] >= TTL:
            hit = self.cache[name] = (t, self.probe(m))
        ok, _ = pick.judge(m, hit[1], {})
        return not ok

    def take(self, label, old_offline, age, grace):
        """原定机器的任务该不该接走：旧的离线判断成立就接（机器空着但编译机程序挂了，探测看不出，#136）；
        否则清单查得到按谁空谁跑（忙或连不上且排队超 grace 秒）。"""
        if old_offline: return True
        v = self.busy(label)
        return bool(v) and age > grace
