"""dispatch 改派逻辑离线测试：python3 tests/test_dispatch.py（不连 GitHub、不起编译机）"""
import importlib.util, os, tempfile
spec = importlib.util.spec_from_file_location('d', os.path.join(os.path.dirname(__file__), '..', 'bin', 'ci', 'dispatch.py'))
d = importlib.util.module_from_spec(spec); spec.loader.exec_module(d)
d.ALERTS = tempfile.mktemp()
d.DEV_RUNNERS = {'app': {'label': 'app-dev', 'reassign': True}, 'win': 'win-dev'}
clock = [1000.0]
w = d.DevWatch(now=lambda: clock[0])
job = lambda i, *l: {'id': i, 'labels': list(l)}
alerts = lambda: open(d.ALERTS).read() if os.path.exists(d.ALERTS) else ''

# 服务器自己的任务照旧
assert d.classify('app', job(1, 'self-hosted', 'goxf-server'), w) is False
assert d.classify('app', job(2, 'self-hosted', 'goxf-server', 'light'), w) is True
# 开发机在线：开发机任务不接
w.update({'app': {'online': True}})
assert d.classify('app', job(3, 'self-hosted', 'app-dev'), w) is None
# 刚离线 9 分钟：还不接
w.update({'app': {'online': False}}); clock[0] += 540; w.update({'app': {'online': False}})
assert d.classify('app', job(3, 'self-hosted', 'app-dev'), w) is None and alerts() == ''
# 超过 10 分钟：接，记一条离线提醒（只记一次）
clock[0] += 61; w.update({'app': {'online': False}}); w.update({'app': {'online': False}})
k = d.classify('app', job(3, 'self-hosted', 'app-dev'), w)
assert k == ('dev', ('self-hosted', 'app-dev')) and d.is_heavy(k)
assert alerts().count('离线超过') == 1
# windows 任务：不接，只提醒一次
assert d.classify('app', job(4, 'self-hosted', 'Windows', 'app-dev'), w) is None
assert d.classify('app', job(4, 'self-hosted', 'Windows', 'app-dev'), w) is None
assert alerts().count('只能在 Windows') == 1
# 没写 reassign 的仓库：离线也不接
w.update({'win': {'online': False}}); clock[0] += 700; w.update({'win': {'online': False}})
assert w.offline('win') and d.classify('win', job(7, 'self-hosted', 'win-dev'), w) is None
# 别的仓库的开发机标签不接
assert d.classify('other', job(5, 'self-hosted', 'app-dev'), w) is None
# 恢复在线：停止改派并提醒
w.update({'app': {'online': True}})
assert d.classify('app', job(6, 'self-hosted', 'app-dev'), w) is None and '恢复在线' in alerts()
# 接口出错（unknown）不算离线
w2 = d.DevWatch(now=lambda: clock[0])
for _ in range(3): w2.update({'app': {'online': False, 'unknown': True}}); clock[0] += 400
assert not w2.offline('app')
# 重任务判断
assert d.is_heavy(False) and not d.is_heavy(True) and not d.is_heavy(d.PICK)
print('dispatch 测试：通过')

# 409：同名离线残留删掉再注册一次；在线的同名不删
import io, urllib.error
calls = []
def fake_api(m, path, body=None, state={'n': 0}):
    calls.append((m, path))
    if path.endswith('generate-jitconfig'):
        state['n'] += 1
        if state['n'] == 1: raise urllib.error.HTTPError(path, 409, 'Conflict', {}, io.BytesIO(b''))
        return {'encoded_jit_config': 'CFG'}
    if m == 'GET': return {'runners': [{'id': 9, 'name': 'server-app-1', 'status': 'offline'},
                                       {'id': 8, 'name': 'server-app-2', 'status': 'offline'}]}
    return {}
d.api, d.log = fake_api, lambda *a: None
assert d.jitconfig('app', 'server-app-1', []) == 'CFG'
assert [c for c in calls if c[0] == 'DELETE'] == [('DELETE', f'/repos/{d.OWNER}/app/actions/runners/9')]
def busy_api(m, path, body=None):
    if path.endswith('generate-jitconfig'): raise urllib.error.HTTPError(path, 409, 'Conflict', {}, io.BytesIO(b''))
    return {'runners': [{'id': 9, 'name': 'server-app-1', 'status': 'online'}]}
d.api = busy_api
try: d.jitconfig('app', 'server-app-1', []); assert False
except urllib.error.HTTPError as e: assert e.code == 409

# 排队超过 10 分钟：每个任务只提醒一次
d.JOBINFO.update({101: {'age': 700, 'pr': 12}, 102: {'age': 300}})
jobs = [('', 'app', 101, True), ('', 'app', 102, True)]
d.warn_pending(jobs); d.warn_pending(jobs)
assert alerts().count('PR #12 任务 101 已排队 11 分钟') == 1 and '任务 102' not in alerts()
print('test_dispatch 409/排队提醒 通过')

# 补查最近运行：status 筛选漏掉的排队运行也要看到（2026-12-05 加，教训 2026-12-04）
def list_api(m, path, body=None):
    if 'status=queued' in path: return {'workflow_runs': []}   # 筛选漏了
    if 'status=in_progress' in path: return {'workflow_runs': [{'id': 2, 'status': 'in_progress'}]}
    return {'workflow_runs': [{'id': 1, 'status': 'queued'}, {'id': 2, 'status': 'in_progress'}, {'id': 3, 'status': 'completed'}]}
d.api = list_api; d.QUEUED_RUNS.clear()
assert sorted(r['id'] for r in d.candidate_runs('app')) == [1, 2]
assert [(r, x['id']) for r, x in d.QUEUED_RUNS] == [('app', 1)]
print('test_dispatch 补查最近运行 通过')

# 东京 A1 离线超 10 分钟：只提醒一次，排队超 3 分钟的 goxf-a1 任务改派服务器；ARM64/Windows 不接（2026-12-09 加，依据：全流程走查，用户 2026-12-09 21:11 北京批）
import time as _t
assert d.A1 == 'goxf-a1'   # 主服务器默认设定
iso = lambda ago: _t.strftime('%Y-%m-%dT%H:%M:%SZ', _t.gmtime(_t.time() - ago))
a1job = lambda i, ago, *l: {'id': i, 'labels': ['self-hosted', 'goxf-a1'] + list(l), 'created_at': iso(ago)}
d.a1watch = d.DevWatch(now=lambda: clock[0], msgs=('A1 离线', 'A1 恢复'))
open(d.ALERTS, 'w').close()
runners = {'app': [{'name': 'server-app-9', 'status': 'online', 'labels': [{'name': 'goxf-a1'}]}], 'other': []}
rof = lambda r: runners[r]
d.A1_JOBS[:] = []
assert d.a1_state(rof) == {'unknown': True}                       # 没有 goxf-a1 任务：不计时
d.A1_JOBS[:] = [('app', 60)]
assert d.a1_state(rof) == {'unknown': True}                       # 刚排队：等 A1 来接
d.A1_JOBS[:] = [('app', 400)]
assert d.a1_state(rof, ['app', 'other']) == {'online': False}     # 服务器自己的 server- 编译机不算 A1 在线
for _ in range(3): d.a1watch.update({'goxf-a1': d.a1_state(rof)}); clock[0] += 400
assert d.a1watch.offline('goxf-a1') and alerts().count('A1 离线') == 1
assert d.classify('app', a1job(20, 400, 'light'), w) == ('a1', ('self-hosted', 'goxf-a1', 'light'))
assert d.classify('app', a1job(21, 30), w) is None                # 新排队的先留给 A1（看它恢复没有）
assert d.classify('app', a1job(22, 400, 'ARM64'), w) is None and d.classify('app', a1job(22, 400, 'ARM64'), w) is None
assert alerts().count('ARM64/Windows') == 1
runners['other'] = [{'name': 'a1-other-5', 'status': 'online', 'labels': [{'name': 'goxf-a1'}]}]
assert d.a1_state(rof, ['app', 'other']) == {'online': True}      # A1 在别的仓库忙也算在线
d.a1watch.update({'goxf-a1': {'online': True}}); d.a1watch.update({'goxf-a1': {'online': True}})
assert not d.a1watch.offline('goxf-a1') and alerts().count('A1 恢复') == 1
assert d.classify('app', a1job(23, 400), w) is None
d.A1_JOBS[:] = []
print('test_dispatch A1 离线改派 通过')

# 按容量派（2026-12-13）：per=0 不看内存；内存够、负载低才开
assert d.room_for_heavy(per=0) is True
assert d.room_for_heavy(per=1.5, reserve=1, mem=4, load=1.4, cores=8) is True
assert d.room_for_heavy(per=1.5, reserve=1, mem=2, load=1.4, cores=8) is False   # 4-1 够、2-1 不够
assert d.room_for_heavy(per=1.5, reserve=1, mem=8, load=8.5, cores=8) is False   # 负载满
print('test_dispatch 按容量派 通过')

# 主服务器不改派接走（2026-12-13 加，依据：教训 2026-12-13 GoPlus 后端串行在主服务器内存上限下被限流；用户 2026-12-13 13:17 北京「那就按建议来」）
d.a1watch = d.DevWatch(now=lambda: clock[0], msgs=('A1 离线', 'A1 恢复'))
d.A1_JOBS[:] = [('app', 400)]
for _ in range(3): d.a1watch.update({'goxf-a1': d.a1_state(lambda r: [])}); clock[0] += 400
assert d.a1watch.offline('goxf-a1')
named = lambda i, name, *l: dict(a1job(i, 400, *l), name=name)
d.NO_REASSIGN = ['GoPlus:后端', 'app']
assert d.classify('GoPlus', named(30, '后端 pytest'), w) is None          # 登记的任务名开头：A1 离线也不接
assert d.classify('GoPlus', named(31, '前端 node --test'), w) == ('a1', ('self-hosted', 'goxf-a1'))   # 同仓库别的任务照常改派
assert d.classify('app', named(32, '随便'), w) is None                    # 只写仓库名：整个仓库都不改派
w.update({'app': {'online': False}}); clock[0] += 700; w.update({'app': {'online': False}})
assert w.offline('app') and d.classify('app', job(33, 'self-hosted', 'app-dev'), w) is None   # 开发机改派也拦
assert d.classify('app', job(34, 'self-hosted', 'goxf-server'), w) is False   # 直接写本机标签的任务照接（项目自己选的）
assert d.classify('GoPlusX', named(35, '后端 pytest'), w) is not None      # 仓库名要完全相同
d.NO_REASSIGN = []
assert d.classify('GoPlus', named(36, '后端 pytest'), w) == ('a1', ('self-hosted', 'goxf-a1'))   # 默认空：老行为
d.A1_JOBS[:] = []
print('test_dispatch 不改派名单 通过')

# run_one 登记收尾、跑完注销（不起真编译机）
import types
started = []
class FakeP:
    pid = 0
    def wait(self, timeout=None): assert d.RP.jobs.get(77, {}).get('runner') == 'server-app-77'; return 0
d.jitconfig = lambda *a: 'CFG'
d.JOBS = tempfile.mkdtemp()
d.subprocess = types.SimpleNamespace(run=lambda *a, **k: None, Popen=lambda *a, **k: started.append(a) or FakeP(),
                                     TimeoutExpired=Exception)
d.run_one('app', 77, False)
assert started and 77 not in d.RP.jobs
print('test_dispatch 收尾登记 通过')
