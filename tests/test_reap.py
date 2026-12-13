"""reap 离线测试（假 GitHub、假进程，不杀真进程）：python3 tests/test_reap.py
2026-12-13 加，依据：教训 2026-12-13 GitHub 已结束的任务本机还在跑、占着重任务名额。"""
import os, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'bin', 'ci'))
import reap

T0 = 1_800_000_000
iso = lambda t: time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))
clock = [T0]
jobs, calls, killed, logs = {}, [], [], []
def api(m, path, body=None):
    calls.append(path)
    v = jobs[int(path.rsplit('/', 1)[1])]
    if isinstance(v, Exception): raise v
    return v
class P:
    def __init__(self, rc=None): self.rc, self.pid = rc, 0
    def poll(self): return self.rc
r = reap.Reaper(api, 'O', lambda *a: logs.append(' '.join(map(str, a))), now=lambda: clock[0],
                kill=lambda p, d: killed.append(d) or 3)

jobs[1] = {'status': 'in_progress', 'runner_name': 'server-app-1'}
r.add(1, 'app', 'server-app-1', P(), '/j/1')
r.step(); assert calls == []                                   # 还没到 INTERVAL：不查
clock[0] += reap.INTERVAL; r.step()
assert calls == ['/repos/O/app/actions/jobs/1'] and killed == []   # 在跑：不动
jobs[1] = {'status': 'completed', 'conclusion': 'failure', 'runner_name': 'server-app-1', 'completed_at': iso(clock[0] - 30)}
clock[0] += reap.INTERVAL - 1; r.step(); assert len(calls) == 1   # 间隔内不重复查
clock[0] += 1; jobs[1]['completed_at'] = iso(clock[0] - 30); r.step()
assert killed == [] and len(calls) == 2                         # 刚结束 30 秒：给编译机自己退出的时间
clock[0] += reap.INTERVAL; r.step()
assert killed == ['/j/1'] and r.reaped(1) and '收尾 app 1' in logs[-1] and 'failure' in logs[-1]
clock[0] += reap.INTERVAL; r.step(); assert killed == ['/j/1']   # 只收一次

# 接口出错：不杀；别的编译机跑的：不杀；自己已退出：不查
jobs[2] = RuntimeError('boom'); r.add(2, 'app', 'server-app-2', P(), '/j/2')
jobs[3] = {'status': 'completed', 'runner_name': 'server-app-9', 'completed_at': iso(T0)}; r.add(3, 'app', 'server-app-3', P(), '/j/3')
r.add(4, 'app', 'server-app-4', P(rc=0), '/j/4')
n = len(calls); clock[0] += reap.INTERVAL; r.step()
assert killed == ['/j/1'] and len(calls) == n + 2 and any('查任务状态失败' in l for l in logs)
r.drop(2); r.drop(3); r.drop(4); assert set(r.jobs) == {1}

# tree：后代 + 任务目录里的进程，不含自己
kids = {10: [11, 12], 11: [13], 99: [100]}
assert reap.tree(10, '/j', children=kids, in_dir=lambda d: [55, os.getpid()]) == {10, 11, 12, 13, 55}
assert reap.tree(10, children=kids) == {10, 11, 12, 13}

# kill_tree 实测：真起一个子进程树（sh -> sleep），在临时目录里，能全部结束
d = tempfile.mkdtemp()
p = subprocess.Popen(['sh', '-c', 'sleep 300 & sleep 300; wait'], cwd=d)
time.sleep(0.3)
assert len(reap.tree(p.pid, d)) >= 3
reap.kill_tree(p, d, sleep=lambda s: time.sleep(0.3))
p.wait(timeout=5)
time.sleep(0.2)
left = [x for x in reap._in_dir(d) if os.path.exists(f'/proc/{x}')]
assert left == [], left
print('reap 测试：通过')
