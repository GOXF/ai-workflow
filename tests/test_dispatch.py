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
