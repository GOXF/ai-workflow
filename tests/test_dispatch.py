"""dispatch 改派逻辑离线测试：python3 tests/test_dispatch.py（不连 GitHub、不起编译机）"""
import importlib.util, os, tempfile, json
cfg = tempfile.TemporaryDirectory()
os.environ.update(GOXF_CI_MACHINES=os.path.join(cfg.name, "machines"), GOXF_CI_CONFIG=os.path.join(cfg.name, "cfg"), GOXF_CI_ARCH="x64")
with open(os.environ["GOXF_CI_MACHINES"], "w") as f:
    json.dump([dict(name="server", kind="ci", os="linux", arch="x64", labels=["goxf-server"])], f)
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
# 开发机离线超过 10 分钟：只提醒一次（2026-12-13 起任务按能力接，不再靠离线改派，见 tests/test_any_free.py）
w.update({'app': {'online': False}}); clock[0] += 540; w.update({'app': {'online': False}})
assert not w.offline('app') and alerts() == ''
clock[0] += 61; w.update({'app': {'online': False}}); w.update({'app': {'online': False}})
assert w.offline('app') and alerts().count('离线超过') == 1
# 开发机任务按 Windows 算：Linux 主服务器离线也不接
d.LMAP = d.caps.label_map({'dev_runners': d.DEV_RUNNERS})
assert d.classify('app', dict(job(3, 'self-hosted', 'app-dev'), created_at='2000-01-01T00:00:00Z'), w) is None
# 恢复在线：提醒
w.update({'app': {'online': True}})
assert not w.offline('app') and '恢复在线' in alerts()
# 接口出错（unknown）不算离线
w2 = d.DevWatch(now=lambda: clock[0])
for _ in range(3): w2.update({'app': {'online': False, 'unknown': True}}); clock[0] += 400
assert not w2.offline('app')
# 重任务判断
assert d.is_heavy(False) and not d.is_heavy(True) and not d.is_heavy(d.PICK)
assert d.is_heavy(('any', ('self-hosted', 'linux'))) and not d.is_heavy(('any', ('self-hosted', 'linux', 'light')))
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
    if m == 'GET': return {'runners': [{'id': 9, 'name': 'server-app-1', 'status': 'offline', 'busy': False},
                                       {'id': 8, 'name': 'server-app-2', 'status': 'offline'}]}
    return {}
d.api, d.log = fake_api, lambda *a: None
assert d.jitconfig('app', 'server-app-1', [], lambda: True) == 'CFG'
assert [c for c in calls if c[0] == 'DELETE'] == [('DELETE', f'/repos/{d.OWNER}/app/actions/runners/9')]
# 409 后禁用：不能删除、不能第二次申请注册。
calls.clear()
steps = iter((True, False))
d.api = lambda m, p, b=None: fake_api(m, p, b, {"n": 0})
try: d.jitconfig('app', 'server-app-1', [], lambda: next(steps))
except PermissionError: pass
else: raise AssertionError
assert [method for method, _ in calls] == ['POST', 'GET']
def busy_api(m, path, body=None):
    if path.endswith('generate-jitconfig'): raise urllib.error.HTTPError(path, 409, 'Conflict', {}, io.BytesIO(b''))
    return {'runners': [{'id': 9, 'name': 'server-app-1', 'status': 'online'}]}
d.api = busy_api
try: d.jitconfig('app', 'server-app-1', [], lambda: True); assert False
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

import time as _t
# 东京 A1 离线改派（2026-12-09）已由「谁空谁接」取代（2026-12-13，tests/test_any_free.py）

# 按容量派（2026-12-13）：per=0 不看内存；内存够、负载低才开
assert d.room_for_heavy(per=0) is True
assert d.room_for_heavy(per=1.5, reserve=1, mem=4, load=1.4, cores=8) is True
assert d.room_for_heavy(per=1.5, reserve=1, mem=2, load=1.4, cores=8) is False   # 4-1 够、2-1 不够
assert d.room_for_heavy(per=1.5, reserve=1, mem=8, load=8.5, cores=8) is False   # 负载满
print('test_dispatch 按容量派 通过')

# 不改派名单（2026-12-13）用例搬到 tests/test_any_free.py（按能力接之后的语义）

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
os.mkdir(os.path.join(d.JOBS, "77"))
marker = os.path.join(d.JOBS, "77", "old")
with open(marker, "w") as stream: stream.write("pending")
d.run_one("app", 77, False)
assert len(started) == 1 and os.path.isfile(marker)
print('test_dispatch 收尾登记 通过')
