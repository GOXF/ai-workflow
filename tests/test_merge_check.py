"""merge-check 离线测试（假 GitHub）：python3 tests/test_merge_check.py"""
import importlib.util, os, re
spec = importlib.util.spec_from_file_location('mc', os.path.join(os.path.dirname(__file__), '..', 'bin', 'merge-check.py'))
mc = importlib.util.module_from_spec(spec); spec.loader.exec_module(mc)

mc.policy = lambda repo: {"pull_request": ["check.yml"], "push": ["check.yml"]}
files = {}
def fake(prs, runs, contains, main_after, commit_prs, mb='c'*39+'0', train_sha='b'*39+'1'):
    def gh(p):
        if '/files?' in p: return files.get(re.search(r'pulls/(\d+)', p).group(1), [])
        if m := re.match(r'/repos/r/pulls/(\d+)$', p): return prs[m.group(1)]
        if m := re.search(r'head_sha=(\w+)', p):
            sha = m.group(1)
            key = 'main' if sha == '0'*40 else sha
            event = 'pull_request' if 'event=pull_request' in p else 'push'
            number = next((int(n) for n, v in prs.items() if v['head']['sha'] == sha), 1)
            return {'workflow_runs': [dict(r, id=1, path='.github/workflows/check.yml', run_number=1,
                run_attempt=1, head_sha=sha, event=event, head_branch='train/x' if sha == train_sha else 'main',
                pull_requests=[dict(number=number, head=dict(sha=sha), base=dict(sha='0'*40))]) for r in runs.get(key, [])]}
        if 'runs?branch=' in p: return {'workflow_runs': runs.get('main', [])}
        if '/branches/' in p: return {'commit': {'sha': train_sha}}
        if m := re.match(r'/repos/r/compare/(\w+)\.\.\.(\w+)$', p):
            a, b = m.groups()
            if a == 'main': return {'merge_base_commit': {'sha': mb}}
            if a == mb and b == 'main': return {'commits': [{'sha': s} for s in main_after]}
            return {'status': 'ahead' if a in contains else 'diverged'}
        if m := re.match(r'/repos/r/commits/(\w+)/pulls', p): return commit_prs.get(m.group(1), [])
        raise AssertionError(p)
    return gh

G = [{'name': 'check', 'status': 'completed', 'conclusion': 'success'}]
R = [{'name': 'check', 'status': 'completed', 'conclusion': 'failure'}]
def pr(h, title='x'): return {'state': 'open', 'draft': False, 'mergeable': True, 'title': title, 'body': '负责：Hark/tester · 预计 2026-12-06 14:00 北京', 'head': {'sha': h}, 'base': {'ref': 'main', 'sha':'0'*40}}
prs = {'1': pr('a'*39+'1'), '2': pr('a'*39+'2'), '3': pr('a'*39+'3', '修主线 x')}

# 打包绿、第一个还没合：放行
gh = fake(prs, {'b'*39+'1': G, 'c'*39+'0': G, 'a'*39+'1': G, 'a'*39+'2': G, 'main': G}, {'a'*39+'1', 'a'*39+'2'}, [], {})
assert mc.check(gh, 'r', '1', 'train/x')[0] == []
# 第一个已合（主线多了 C1，属于本批）：第二个仍放行——旧写法「基于当前主线」会在这里拦
gh = fake(prs, {'b'*39+'1': G, 'c'*39+'0': G, 'a'*39+'1': G, 'a'*39+'2': G, 'main': G}, {'a'*39+'1', 'a'*39+'2'}, ['C1'], {'C1': [{'head': {'sha': 'a'*39+'1'}}]})
assert mc.check(gh, 'r', '2', 'train/x')[0] == []
# 打包绿不能代替单个 PR 的红灯
mixed = fake(prs, {'b'*39+'1': G, 'c'*39+'0': G, 'a'*39+'1': R, 'main': G}, {'a'*39+'1'}, [], {})
assert mc.check(mixed, 'r', '1', 'train/x')[0]
# 主线进了本批以外的提交：拦
gh = fake(prs, {'b'*39+'1': G, 'c'*39+'0': G, 'a'*39+'1': G, 'a'*39+'2': G, 'main': G}, {'a'*39+'1', 'a'*39+'2'}, ['C9'], {'C9': [{'head': {'sha': 'a'*39+'9'}}]})
assert any('本批以外' in w for w in mc.check(gh, 'r', '2', 'train/x')[0])
# 打包红：拦
gh = fake(prs, {'b'*39+'1': R, 'c'*39+'0': G}, {'a'*39+'1', 'a'*39+'2'}, [], {})
assert mc.check(gh, 'r', '1', 'train/x')[0]
# PR 头不在打包里：拦
gh = fake(prs, {'b'*39+'1': G, 'c'*39+'0': G, 'a'*39+'1': G, 'a'*39+'2': G, 'main': G}, {'a'*39+'1'}, [], {})
assert any('不在打包' in w for w in mc.check(gh, 'r', '2', 'train/x')[0])
# 开跑时主线红：拦
gh = fake(prs, {'b'*39+'1': G, 'c'*39+'0': R}, {'a'*39+'1'}, [], {})
assert any('主线' in w for w in mc.check(gh, 'r', '1', 'train/x')[0])
# 修主线的 PR 不进打包
assert any('单独合' in w for w in mc.check(fake(prs, {}, set(), [], {}), 'r', '3', 'train/x')[0])
# 不打包：老行为——主线红拦普通 PR，正文或标题不能豁免修主线
gh = fake(prs, {'a'*39+'1': G, 'a'*39+'3': G, 'main': R}, set(), [], {})
assert mc.check(gh, 'r', '1')[0] and mc.check(gh, 'r', '3')[0]
# 正文只是顺带提到「修主线」不算
p4 = pr('a'*39+'4'); p4['body'] = '说明：修主线的 PR 不进打包'; prs['4'] = p4
gh = fake(prs, {'a'*39+'4': G, 'main': R}, set(), [], {})
assert mc.check(gh, 'r', '4')[0]
p5 = pr('a'*39+'5'); p5['body'] = '负责：Hark/tester · 预计 2026-12-06 14:00 北京\nx\n修主线：lint 错\n'; prs['5'] = p5
gh = fake(prs, {'a'*39+'5': G, 'main': R}, set(), [], {})
assert mc.check(gh, 'r', '5')[0]
# 「负责」行（2026-12-06 加）：缺行或账号写组织名拦；机器人豁免
gh = fake(prs, {'a'*39+'6': G, 'main': G}, set(), [], {})
p6 = pr('a'*39+'6'); p6['body'] = '负责：Hark/GOXF'; prs['6'] = p6
assert any('负责' in w for w in mc.check(gh, 'r', '6')[0])
p6['body'] = ''; p6['user'] = {'login': 'dependabot[bot]', 'type': 'Bot'}
assert mc.check(gh, 'r', '6')[0] == []
print('merge-check 测试：12 组通过')

# merge.py --fp：指纹不一致拒绝、一致放行、不传拒绝（2026-12-05 加）
import hashlib, sys, tempfile
spec2 = importlib.util.spec_from_file_location('mg', os.path.join(os.path.dirname(__file__), '..', 'bin', 'merge.py'))
mg = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(mg)
rf = tempfile.mktemp(); open(rf, 'wb').write('规则'.encode())
cur = hashlib.sha256('规则'.encode()).hexdigest()[:12]
assert mg.fp_ok(cur, rf)[0] and mg.fp_ok(cur.upper(), rf)[0]
assert mg.fp_ok('000000000000', rf) == (False, mg.fp_ok('000000000000', rf)[1]) and '不一致' in mg.fp_ok('000000000000', rf)[1]
assert not mg.fp_ok(None, rf)[0] and '没传 --fp' in mg.fp_ok(None, rf)[1]
print('merge --fp 测试：通过')

# 方法、实际写入与拒绝路径见 test_merge_auth.py。

# 规则类改动没写走查就拦（2026-12-11）
files['1'] = [{'filename': 'AGENTS.md'}]
why, _ = mc.check(fake(prs, {'a'*39+'1': G, 'main': G}, [], [], {}), 'r', '1')
assert any('走查' in x for x in why), why
files['1'] = []
print('test_merge_check 走查 通过')
