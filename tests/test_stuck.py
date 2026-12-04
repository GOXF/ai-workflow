"""stuck 离线测试（假 GitHub）：python3 tests/test_stuck.py"""
import importlib.util, os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'bin', 'ci'))
import stuck

T0 = 1_800_000_000
iso = lambda t: time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))
clock = [T0]
calls, alerts, runs = [], [], {}
def api(m, path, body=None):
    calls.append((m, path))
    if m == 'GET': return runs[int(path.rsplit('/', 1)[1])]
    if path.endswith('/cancel'): runs[int(path.split('/')[-2])]['status'] = 'in_progress'
    return {}
sf = tempfile.mktemp()
s = stuck.Stuck(api, 'O', alerts.append, sf, now=lambda: clock[0])
run = lambda i, t, st='queued', pr=None: {'id': i, 'status': st, 'created_at': iso(t), 'pull_requests': [{'number': pr}] if pr else []}
runs[1] = run(1, T0, pr=54); runs[2] = run(2, T0)

# 9 分钟：什么都不做
clock[0] = T0 + 540; s.check([('r', runs[1]), ('r', runs[2])], set())
assert not alerts and not calls
# 11 分钟：调度看不见的 1 提醒一次；看得见的 2 不管
clock[0] = T0 + 660; s.check([('r', runs[1]), ('r', runs[2])], {2}); s.check([('r', runs[1])], {2})
assert alerts == ['r PR #54 运行 1 已排队 11 分钟，调度看不见它的任务'] and not calls
# 16 分钟：取消 1（只一次），2 仍不动
clock[0] = T0 + 960; s.check([('r', runs[1]), ('r', runs[2])], {2})
assert ('POST', '/repos/O/r/actions/runs/1/cancel') in calls and not any('/2/' in p for _, p in calls)
assert '已自动取消' in alerts[-1]
# 取消还没结束：不重跑
n = len(calls); s.check([], set())
assert ('POST', '/repos/O/r/actions/runs/1/rerun') not in calls
# 取消结束：重跑一次，状态写进文件
runs[1]['status'] = 'completed'; s.check([], set())
assert calls.count(('POST', '/repos/O/r/actions/runs/1/rerun')) == 1 and '已自动重跑' in alerts[-1]
# 重启后（新对象读状态文件）重跑的又卡 16 分钟：只提醒，不再取消
s2 = stuck.Stuck(api, 'O', alerts.append, sf, now=lambda: clock[0])
runs[1] = run(1, clock[0]); clock[0] += 960
s2.check([('r', runs[1])], set()); s2.check([('r', runs[1])], set())
assert calls.count(('POST', '/repos/O/r/actions/runs/1/cancel')) == 1
assert sum('已自动重跑过一次' in a for a in alerts) == 1
# 7 天后清掉记录
clock[0] += 8 * 86400; s2.check([], set()); assert 1 not in s2.state
print('stuck 测试：通过')
