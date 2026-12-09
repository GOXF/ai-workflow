"""备用编译机离线测试：python3 tests/test_spare.py（不连 GitHub）"""
import importlib.util, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'bin', 'ci'))
import spare

L = lambda *n: [{'name': x} for x in n]
dev = {'id': 1, 'name': 'dev', 'status': 'online', 'busy': True, 'labels': L('self-hosted', 'Windows', 'app-dev')}
sp = {'id': 2, 'name': 'spare', 'status': 'online', 'busy': False, 'labels': L('self-hosted', 'Windows', 'app-spare')}
srv = {'id': 3, 'name': 'server-app-9', 'status': 'online', 'busy': True, 'labels': L('self-hosted', 'linux', 'app-dev')}

# 分开发机和备用机：备用机带上开发机标签也不算开发机
sp_on = dict(sp, labels=L('self-hosted', 'Windows', 'app-spare', 'app-dev'))
devs, spares = spare.split_runners([dev, sp_on, srv], 'app-dev', 'app-spare')
assert [r['id'] for r in devs] == [1, 3] and [r['id'] for r in spares] == [2]
assert spare.split_runners([dev, sp], 'app-dev', None) == ([dev], [])   # 没登记备用机：行为不变
assert spare.spare_label({'app': {'label': 'app-dev', 'spare': 'app-spare'}, 'x': 'x-dev'}, 'app') == 'app-spare'
assert spare.spare_label({'x': 'x-dev'}, 'x') is None

# 判断
W = spare.WAIT
assert spare.want({'online': True, 'busy': True}, True, [W]) is True          # 开发机忙 + 排队够久
assert spare.want({'online': True, 'busy': True}, True, [W - 1]) is False     # 排队不够久：开发机可能马上接
assert spare.want({'online': True, 'busy': False}, True, [W * 5]) is False    # 开发机空着：不抢
assert spare.want({'online': False}, True, [W]) is True                       # 开发机不在线
assert spare.want({'online': True, 'busy': True}, False, [W * 5]) is False    # 备用机离线（部署中）：不动
assert spare.want({'online': True, 'busy': True}, True, []) is False          # 没排队
assert spare.want({'online': False, 'unknown': True}, True, [W]) is False     # 接口出错：不动

# 加/去标签
calls = []
api = lambda m, path, body=None: calls.append((m, path, body))
s = spare.Spare(api, 'GOXF', lambda *a: None)
st = s.step('app', 'app-dev', 'app-spare', [sp], {'online': True, 'busy': True}, [W + 10, 5])
assert calls == [('POST', '/repos/GOXF/app/actions/runners/2/labels', {'labels': ['app-dev']})], calls
assert st['want'] and st['has_dev_label'] and st['queued'] == 2
calls.clear()   # 已经带着标签、还要：不重复加
s.step('app', 'app-dev', 'app-spare', [sp_on], {'online': True, 'busy': True}, [W + 70])
assert calls == []
# 不要了（排队清空）：去标签，正在跑的也去（任务照跑，跑完不接新的）
s.step('app', 'app-dev', 'app-spare', [dict(sp_on, busy=True)], {'online': True, 'busy': True}, [])
assert calls == [('DELETE', '/repos/GOXF/app/actions/runners/2/labels/app-dev', None)], calls
calls.clear()   # 备用机离线（部署停服务）：不加；离线时还带着标签就去掉
off = dict(sp_on, status='offline')
st = s.step('app', 'app-dev', 'app-spare', [off], {'online': True, 'busy': True}, [W * 3])
assert calls == [('DELETE', '/repos/GOXF/app/actions/runners/2/labels/app-dev', None)] and not st['want'] and not st['online']
calls.clear()
s.step('app', 'app-dev', 'app-spare', [dict(sp, status='offline')], {'online': False}, [W * 3])
assert calls == []
# 改标签出错只记日志，不抛
def bad(m, path, body=None): raise RuntimeError('boom')
assert spare.Spare(bad, 'GOXF', lambda *a: None).step('app', 'app-dev', 'app-spare', [sp], {'online': False}, [W])['want']
print('test_spare 判断/改标签 通过')

# dispatch 接线：备用机在线时，开发机离线也不改派服务器
spec = importlib.util.spec_from_file_location('d', os.path.join(os.path.dirname(__file__), '..', 'bin', 'ci', 'dispatch.py'))
d = importlib.util.module_from_spec(spec); spec.loader.exec_module(d)
d.ALERTS = tempfile.mktemp()
d.DEV_RUNNERS = {'app': {'label': 'app-dev', 'reassign': True, 'spare': 'app-spare'}}
clock = [0.0]; w = d.DevWatch(now=lambda: clock[0])
w.update({'app': {'online': False}}); clock[0] += 700; w.update({'app': {'online': False}})
job = {'id': 9, 'labels': ['self-hosted', 'app-dev']}
d.SPARES['app'] = [sp]
assert d.classify('app', job, w) is None                              # 备用机在线：交给它
d.SPARES['app'] = [dict(sp, status='offline')]
assert d.classify('app', job, w) == ('dev', ('self-hosted', 'app-dev'))  # 备用机离线：照旧改派服务器
# spare_step 用排给开发机的任务的排队时间
calls.clear(); d.SPARE = spare.Spare(api, d.OWNER, lambda *a: None)
d.SPARES['app'] = [sp]; d.DEV_QUEUED[:] = [('app', 9)]; d.JOBINFO[9] = {'age': W + 1}
d.spare_step({'app': {'online': True, 'busy': True}})
assert calls and calls[0][0] == 'POST' and d.SPARE.state['app']['want']
print('test_spare dispatch 接线 通过')
