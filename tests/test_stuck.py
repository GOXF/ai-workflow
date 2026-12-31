"""stuck 离线测试（假 GitHub）：python3 tests/test_stuck.py"""
import importlib.util, os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'bin', 'ci'))
import stuck

T0 = 1_800_000_000
iso = lambda t: time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))
clock = [T0]
calls, alerts, runs = [], [], {}
RUNNERS, JOBS = {}, {}   # 仓库 -> 编译机清单；run id -> 任务清单
def api(m, path, body=None):
    if m == 'GET' and '/actions/runners' in path: return {'runners': RUNNERS.get(path.split('/')[3], [])}
    if m == 'GET' and path.split('?')[0].endswith('/jobs'): return {'jobs': JOBS.get(int(path.split('/')[-2]), [])}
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

# ---- 2026-12-29：常驻编译机按实际状态判断 ----
calls.clear(); alerts.clear(); clock[0] = T0
s3 = stuck.Stuck(api, 'O', alerts.append, tempfile.mktemp(), now=lambda: clock[0])
L = ['self-hosted', 'spare-x']
rn = lambda name, st, busy, labels=L: {'name': name, 'status': st, 'busy': busy, 'labels': [{'name': x} for x in labels]}
JOBS[10] = [{'status': 'completed', 'labels': L}, {'status': 'queued', 'labels': L}]
runs[10] = run(10, T0, pr=7)
# 编译机在线在忙：40 分钟不取消、不提醒；60 分钟后提醒一次（旁边空闲的一次性编译机不算）
RUNNERS['d'] = [rn('spare-x', 'online', True), rn('jit-d-123', 'online', False)]
for t in (960, 2400): clock[0] = T0 + t; s3.check([('d', runs[10])], set())
assert not calls and not alerts, (calls, alerts)
clock[0] = T0 + 3700; s3.check([('d', runs[10])], set()); s3.check([('d', runs[10])], set())
assert not calls and len(alerts) == 1 and '一直在忙' in alerts[0]
# 调度临时编译机（名字 -仓库-任务号）不算常驻：只剩它时按公共池处理
assert stuck.is_jit('d', {'name': 'goxf-d-99'}) and not stuck.is_jit('d', {'name': 'spare-x'})
# 编译机离线（掉线但还标着忙＝多半卡死，也算离线）：只提醒一次，不取消
RUNNERS['d'] = [rn('spare-x', 'offline', True)]
alerts.clear(); s3.check([('d', runs[10])], set()); s3.check([('d', runs[10])], set())
assert not calls and len(alerts) == 1 and '离线' in alerts[0]
# 在线空闲：第一次看到起 5 分钟内不动，超过 5 分钟取消一次，结束后重跑
RUNNERS['d'] = [rn('spare-x', 'online', False)]
alerts.clear(); s3.check([('d', runs[10])], set())
clock[0] += 240; s3.check([('d', runs[10])], set()); assert not calls
clock[0] += 120; s3.check([('d', runs[10])], set())
assert ('POST', '/repos/O/d/actions/runs/10/cancel') in calls and '在线空闲' in alerts[-1]
runs[10]['status'] = 'completed'; s3.check([], set())
assert ('POST', '/repos/O/d/actions/runs/10/rerun') in calls
# 空闲中途编译机又忙了：计时清零
JOBS[11] = [{'status': 'queued', 'labels': L}]; runs[11] = run(11, clock[0] - 700)
s3.check([('d', runs[11])], set()); clock[0] += 200
RUNNERS['d'] = [rn('spare-x', 'online', True)]; s3.check([('d', runs[11])], set())
RUNNERS['d'] = [rn('spare-x', 'online', False)]; clock[0] += 200; s3.check([('d', runs[11])], set())
assert ('POST', '/repos/O/d/actions/runs/11/cancel') not in calls
# 查编译机出错：这一轮不动（不按旧规则误取消）
def bad(m, path, body=None):
    if '/actions/runners' in path: raise OSError('boom')
    return api(m, path, body)
s4 = stuck.Stuck(bad, 'O', alerts.append, tempfile.mktemp(), now=lambda: clock[0])
runs[12] = run(12, clock[0] - 3000); n = len(calls); s4.check([('d', runs[12])], set())
assert len(calls) == n
# ---- 2026-12-31：已开跑/已被领走的任务不取消（12-29 18:54 北京 一个仓库的测速任务刚被常驻编译机接走即被取消）----
calls.clear(); alerts.clear()
s5 = stuck.Stuck(api, 'O', alerts.append, tempfile.mktemp(), now=lambda: clock[0])
P = ['self-hosted', 'spare-p']
RUNNERS['p'] = [rn('spare-p', 'online', True, P)]
# 运行列表仍标 queued（已排 79 分钟），但唯一没跑完的测速任务已开跑：不取消、不提醒（改前落进公共池分支直接取消）
JOBS[20] = [{'status': 'completed', 'labels': ['self-hosted', 'goxf-any', 'linux']},
            {'status': 'in_progress', 'labels': P, 'runner_name': 'spare-p', 'runner_id': 9}]
runs[20] = run(20, clock[0] - 79 * 60, pr=7)
s5.check([('p', runs[20])], set()); s5.check([('p', runs[20])], set())
assert not calls and not alerts, (calls, alerts)
# 排队中但已被编译机领走（带 runner）：同样不动
JOBS[21] = [{'status': 'queued', 'labels': P, 'runner_name': 'spare-p', 'runner_id': 9}]
runs[21] = run(21, clock[0] - 79 * 60)
s5.check([('p', runs[21])], set()); assert not calls and not alerts
# 公共池任务（没有对应常驻编译机）有一段已在跑：不取消整条运行
JOBS[22] = [{'status': 'in_progress', 'labels': ['self-hosted', 'goxf-any', 'linux'], 'runner_name': 'a1-x'},
            {'status': 'queued', 'labels': ['self-hosted', 'goxf-any', 'linux']}]
runs[22] = run(22, clock[0] - 20 * 60)
s5.check([('r', runs[22])], set()); assert not calls and not alerts
# 任务都已结束、运行列表还没更新：不动
JOBS[23] = [{'status': 'completed', 'labels': P}]; runs[23] = run(23, clock[0] - 30 * 60)
s5.check([('p', runs[23])], set()); assert not calls and not alerts
# 竞态：判卡住时任务还在排队，取消前复查已被领走 → 放弃取消，只提醒一次
seq = {24: [[{'status': 'queued', 'labels': ['self-hosted', 'goxf-any', 'linux']}],
            [{'status': 'in_progress', 'labels': ['self-hosted', 'goxf-any', 'linux'], 'runner_name': 'a1-y'}]]}
def racy(m, path, body=None):
    if m == 'GET' and path.split('?')[0].endswith('/jobs') and int(path.split('/')[-2]) in seq:
        q = seq[int(path.split('/')[-2])]; return {'jobs': q.pop(0) if len(q) > 1 else q[0]}
    return api(m, path, body)
s6 = stuck.Stuck(racy, 'O', alerts.append, tempfile.mktemp(), now=lambda: clock[0])
runs[24] = run(24, clock[0] - 20 * 60)
s6.check([('r', runs[24])], set())
assert ('POST', '/repos/O/r/actions/runs/24/cancel') not in calls and 24 not in s6.state
assert any('刚被编译机领走' in a and '不取消' in a for a in alerts), alerts
# 取消前复查出错：这一轮不取消
seq2 = {'n': 0}
def flaky(m, path, body=None):
    if m == 'GET' and path.split('?')[0].endswith('/jobs') and '/runs/25/' in path:
        seq2['n'] += 1
        if seq2['n'] > 1: raise OSError('boom')
        return {'jobs': [{'status': 'queued', 'labels': ['x']}]}
    return api(m, path, body)
s7 = stuck.Stuck(flaky, 'O', alerts.append, tempfile.mktemp(), now=lambda: clock[0])
runs[25] = run(25, clock[0] - 20 * 60)
s7.check([('r', runs[25])], set())
assert ('POST', '/repos/O/r/actions/runs/25/cancel') not in calls and 25 not in s7.state
# 真卡住（任务都在排队、没人领）仍照旧取消
JOBS[26] = [{'status': 'queued', 'labels': ['self-hosted', 'goxf-any', 'linux']}]; runs[26] = run(26, clock[0] - 20 * 60)
s5.check([('r', runs[26])], set())
assert ('POST', '/repos/O/r/actions/runs/26/cancel') in calls
print('stuck 测试：通过')
