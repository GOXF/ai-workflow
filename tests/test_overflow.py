"""溢出层离线测试（假 GitHub）：python3 tests/test_overflow.py"""
import importlib.util, os, tempfile
spec = importlib.util.spec_from_file_location('o', os.path.join(os.path.dirname(__file__), '..', 'bin', 'ci', 'overflow.py'))
o = importlib.util.module_from_spec(spec); spec.loader.exec_module(o)

class GH:
    def __init__(s): s.calls, s.private, s.runs = [], True, []
    def __call__(s, m, p, body=None):
        s.calls.append((m, p, body))
        if m == 'PATCH' and p == '/repos/O/app' : s.private = body['visibility'] == 'private'
        if m == 'GET' and '/actions/runs?created' in p: return {'workflow_runs': s.runs}
        if m == 'GET' and p == '/repos/O/app': return {'private': s.private}
        return {}
clock = [10000.0]; alerts = []
def mk(gh, check=lambda *a: []):
    return o.Overflow(gh, 'O', alerts.append, {'overflow': ['app']}, tempfile.mkdtemp(), '/dev/null', now=lambda: clock[0], check=check)
W = lambda age, ev='pull_request', pr=7: [{'age': age, 'event': ev, 'run': 1, 'pr': pr}]

gh = GH(); ov = mk(gh)
ov.consider('app', W(600)); assert gh.private and not alerts                       # 不到 15 分钟不转
ov.consider('app', W(1000, 'push', None)); assert gh.private                        # push 的运行不处理
ov.consider('other', W(1000)); assert gh.private                                   # 没登记的仓库不转
ov.consider('app', W(1000)); assert not gh.private and 'app' in ov.public()       # 转公开
assert ('PATCH', '/repos/O/app/pulls/7', {'state': 'closed'}) in gh.calls and ('PATCH', '/repos/O/app/pulls/7', {'state': 'open'}) in gh.calls
gh.runs = [{'id': 9, 'status': 'in_progress'}]; ov.tick(); assert not gh.private   # 还在跑：不转回
ov2 = mk(gh); ov2.file = ov.file
ov2.state = __import__('json').load(open(ov.file))['state']; assert 'app' in ov2.state   # 状态落盘，重启能接着管
gh.runs = [{'id': 9, 'status': 'completed'}]; ov.tick(); assert gh.private and not ov.public()
assert '转回私有' in alerts[-1] and '核对失败' not in alerts[-1]
ov.consider('app', W(2000)); assert gh.private                                      # 冷却 30 分钟
# 到 1 小时上限：取消没跑完的、转回
clock[0] += 3600; ov.consider('app', W(2000)); assert not gh.private
gh.runs = [{'id': 10, 'status': 'queued'}]; clock[0] += 3600; ov.tick()
assert gh.private and ('POST', '/repos/O/app/actions/runs/10/cancel', None) in gh.calls and '上限' in alerts[-1]
# 前提不满足：不转，只提醒
gh2 = GH(); clock[0] += 9999; ov3 = mk(gh2, check=lambda *a: ['git 历史 有疑似IP 地址'])
ov3.consider('app', W(2000)); assert gh2.private and '前提不满足' in alerts[-1]
# scan
assert o.scan('token ghp_' + 'a' * 30, [], 'x') and o.scan('host my.secret.example', ['my.secret.example'], 'x') and not o.scan('hello', [], 'x')
print('overflow 测试：通过')

# precheck：issue 读不到（403）时，开着 issue 就不转，关着就照常查
import urllib.error
class GH2:
    def __init__(s, has): s.has = has
    def __call__(s, m, p, body=None):
        if '/issues?' in p: raise urllib.error.HTTPError(p, 403, 'Forbidden', None, None)
        if p == '/repos/O/app': return {'has_issues': s.has}
        if 'artifacts' in p: return {'artifacts': []}
        if 'actions/runs' in p: return {'workflow_runs': []}
        return []
o.subprocess = type('S', (), {'run': staticmethod(lambda *a, **k: type('R', (), {'stdout': b''})())})
d = tempfile.mkdtemp(); os.makedirs(d + '/app.git')
assert any('Issues' in w for w in o.precheck(GH2(True), 'O', 'app', [], d, '/dev/null'))
assert o.precheck(GH2(False), 'O', 'app', [], d, '/dev/null') == []

# 外部 PR 审批：转公开之后才设；设不上就马上转回
gh = GH(); ov = mk(gh); clock[0] += 10**6
ov.consider('app', W(1000)); i = [c[:2] for c in gh.calls]
assert i.index(('PATCH', '/repos/O/app')) < i.index(('PUT', '/repos/O/app/actions/permissions/fork-pr-contributor-approval'))
class Bad(GH):
    def __call__(s, m, p, body=None):
        if m == 'PUT': s.calls.append((m, p, body)); raise RuntimeError('422')
        return GH.__call__(s, m, p, body)
gh = Bad(); ov = mk(gh); ov.consider('app', W(1000))
assert gh.private and not ov.public() and '马上转回' in alerts[-1] and not any(c[1].endswith('/pulls/7') for c in gh.calls)
