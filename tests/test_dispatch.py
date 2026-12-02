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
